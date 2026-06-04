"""Medical leave requests: apply, upload certificate (base64), approve/reject."""
import base64
import uuid
from datetime import datetime, timezone, date
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from db import get_db
from auth_utils import get_current_user, require_roles

router = APIRouter(prefix="/medical", tags=["medical"])


class ApplyBody(BaseModel):
    from_date: str
    to_date: str
    reason: str
    certificate_base64: str | None = None  # data URL or raw base64


class DecisionBody(BaseModel):
    decision: str  # approve | reject
    note: str | None = None


@router.post("/apply")
async def apply_leave(body: ApplyBody, user: dict = Depends(get_current_user)):
    if user["role"] != "student":
        raise HTTPException(status_code=403, detail="Only students can apply for medical leave")
    try:
        d_from = date.fromisoformat(body.from_date)
        d_to = date.fromisoformat(body.to_date)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid date format (YYYY-MM-DD)")
    if d_to < d_from:
        raise HTTPException(status_code=400, detail="to_date must be after from_date")

    days = (d_to - d_from).days + 1
    warning = None
    if days > 31:
        warning = "Leave exceeds 1 month. Please submit a physical certificate to your HOD for approval."

    db = get_db()
    doc = {
        "id": str(uuid.uuid4()),
        "student_id": user["id"],
        "student_name": user["name"],
        "department": user.get("department"),
        "from_date": body.from_date,
        "to_date": body.to_date,
        "days": days,
        "reason": body.reason,
        "certificate_base64": body.certificate_base64,
        "status": "pending",
        "warning": warning,
        "reviewer_id": None,
        "note": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.medical_requests.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.get("")
async def list_requests(user: dict = Depends(get_current_user)):
    db = get_db()
    query: dict = {}
    if user["role"] == "student":
        query["student_id"] = user["id"]
    elif user["role"] == "hod":
        query["department"] = user.get("department")
    cursor = db.medical_requests.find(query, {"_id": 0}).sort("created_at", -1)
    return [r async for r in cursor]


@router.post("/{req_id}/decision")
async def decide(req_id: str, body: DecisionBody, user: dict = Depends(require_roles("teacher", "hod", "admin"))):
    if body.decision not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Invalid decision")
    db = get_db()
    req = await db.medical_requests.find_one({"id": req_id}, {"_id": 0})
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")

    # Scope: HOD can only decide requests from their own department
    if user["role"] == "hod" and req.get("department") != user.get("department"):
        raise HTTPException(status_code=403, detail="You can only review requests from your own department")

    # Scope: teacher can only decide for students enrolled in at least one of their subjects
    if user["role"] == "teacher":
        teacher_subjects = [s async for s in db.subjects.find({"teacher_id": user["id"]}, {"_id": 0, "students": 1})]
        enrolled_ids = {sid for s in teacher_subjects for sid in s.get("students", [])}
        if req["student_id"] not in enrolled_ids:
            raise HTTPException(status_code=403, detail="You can only review requests from students in your subjects")

    status = "approved" if body.decision == "approve" else "rejected"
    await db.medical_requests.update_one(
        {"id": req_id},
        {"$set": {"status": status, "note": body.note, "reviewer_id": user["id"]}},
    )
    # If approved, push an alert to the student
    if status == "approved":
        await db.alerts.insert_one({
            "id": str(uuid.uuid4()),
            "title": "Medical Leave Approved",
            "message": f"Your medical leave ({req['from_date']} → {req['to_date']}) has been approved.",
            "scope": "user",
            "target": req["student_id"],
            "severity": "info",
            "created_by": user["id"],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "read_by": [],
        })
    return {"ok": True, "status": status}
