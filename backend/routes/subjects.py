"""Subjects:
- Subjects are created and managed only by HOD/Admin (teachers get read-only access).
- A subject is always assigned to a specific teacher (teacher_id picked by HOD/Admin).
"""
import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from db import get_db
from auth_utils import get_current_user, require_roles
from routes.audit import record as audit_record

router = APIRouter(prefix="/subjects", tags=["subjects"])


class CreateSubjectBody(BaseModel):
    name: str
    code: str
    department: str              # branch (e.g. "CSE")
    semester: int
    teacher_id: str              # MUST be provided by HOD/Admin
    total_planned_classes: int = Field(default=40, ge=1, le=300)


class StudentsBody(BaseModel):
    student_ids: list[str]


@router.get("")
async def list_subjects(user: dict = Depends(get_current_user)):
    db = get_db()
    query: dict = {}
    if user["role"] == "teacher":
        query["teacher_id"] = user["id"]
    elif user["role"] == "student":
        query["students"] = user["id"]
    elif user["role"] == "hod":
        # HOD sees only their department
        query["department"] = user.get("department")
    cursor = db.subjects.find(query, {"_id": 0}).sort("name", 1)
    return [s async for s in cursor]


@router.post("")
async def create_subject(body: CreateSubjectBody, user: dict = Depends(require_roles("admin", "hod"))):
    """Create a subject and assign it to a specific teacher. Admin/HOD only."""
    db = get_db()
    # HODs can only create subjects for their department
    if user["role"] == "hod" and body.department != user.get("department"):
        raise HTTPException(status_code=403, detail="HOD can only create subjects in their own department")

    existing = await db.subjects.find_one({"code": body.code.upper(), "department": body.department, "semester": body.semester})
    if existing:
        raise HTTPException(status_code=409, detail="Subject with this code already exists for that dept/semester")

    teacher = await db.users.find_one({"id": body.teacher_id, "role": "teacher"}, {"_id": 0})
    if not teacher:
        raise HTTPException(status_code=400, detail="Assigned teacher not found")
    if user["role"] == "hod" and teacher.get("department") != user.get("department"):
        raise HTTPException(status_code=403, detail="Teacher is not in your department")

    doc = {
        "id": str(uuid.uuid4()),
        "name": body.name,
        "code": body.code.upper(),
        "teacher_id": teacher["id"],
        "teacher_name": teacher["name"],
        "department": body.department,
        "semester": body.semester,
        "students": [],
        "total_planned_classes": body.total_planned_classes,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.subjects.insert_one(doc)
    doc.pop("_id", None)
    await audit_record("create", "subject", doc["id"], user, department=doc["department"], diff={"name": doc["name"], "code": doc["code"], "teacher_id": doc["teacher_id"]})
    return doc


@router.get("/{subject_id}")
async def get_subject(subject_id: str, user: dict = Depends(get_current_user)):
    db = get_db()
    s = await db.subjects.find_one({"id": subject_id}, {"_id": 0})
    if not s:
        raise HTTPException(status_code=404, detail="Subject not found")
    return s


@router.get("/{subject_id}/students")
async def subject_students(subject_id: str, user: dict = Depends(get_current_user)):
    db = get_db()
    s = await db.subjects.find_one({"id": subject_id}, {"_id": 0})
    if not s:
        raise HTTPException(status_code=404, detail="Subject not found")
    ids = s.get("students", [])
    cursor = db.users.find({"id": {"$in": ids}, "role": "student"}, {"_id": 0, "password_hash": 0, "security_answer_hash": 0}).sort("rollNumber", 1)
    students = [u async for u in cursor]
    return students


@router.post("/{subject_id}/add-students")
async def add_students(subject_id: str, body: StudentsBody, user: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    s = await db.subjects.find_one({"id": subject_id})
    if not s:
        raise HTTPException(status_code=404, detail="Subject not found")
    if user["role"] == "hod" and s.get("department") != user.get("department"):
        raise HTTPException(status_code=403, detail="Not allowed outside your department")
    current = set(s.get("students", []))
    current.update(body.student_ids)
    await db.subjects.update_one({"id": subject_id}, {"$set": {"students": list(current)}})
    return {"ok": True, "count": len(current)}


@router.post("/{subject_id}/remove-students")
async def remove_students(subject_id: str, body: StudentsBody, user: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    s = await db.subjects.find_one({"id": subject_id})
    if not s:
        raise HTTPException(status_code=404, detail="Subject not found")
    if user["role"] == "hod" and s.get("department") != user.get("department"):
        raise HTTPException(status_code=403, detail="Not allowed outside your department")
    current = [sid for sid in s.get("students", []) if sid not in body.student_ids]
    await db.subjects.update_one({"id": subject_id}, {"$set": {"students": current}})
    return {"ok": True, "count": len(current)}


@router.delete("/{subject_id}")
async def delete_subject(subject_id: str, user: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    s = await db.subjects.find_one({"id": subject_id})
    if not s:
        raise HTTPException(status_code=404, detail="Subject not found")
    if user["role"] == "hod" and s.get("department") != user.get("department"):
        raise HTTPException(status_code=403, detail="Not allowed outside your department")
    await db.subjects.delete_one({"id": subject_id})
    await db.attendance.delete_many({"subject_id": subject_id})
    await db.timetable.delete_many({"subject_id": subject_id})
    await audit_record("delete", "subject", subject_id, user, department=s.get("department"), diff={"code": s.get("code"), "name": s.get("name")})
    return {"ok": True}
