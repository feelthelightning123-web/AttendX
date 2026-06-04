"""User management for Admin / HOD: CRUD, filters, activate/deactivate, Excel upload."""
import io
import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from pydantic import BaseModel, EmailStr, Field
import openpyxl

from db import get_db
from auth_utils import get_current_user, require_roles, hash_password

router = APIRouter(prefix="/users", tags=["users"])

ALLOWED_ROLES = {"student", "teacher", "admin", "hod"}


class CreateUserBody(BaseModel):
    name: str
    userId: str
    email: EmailStr
    password: str = Field(min_length=6)
    role: str
    department: str = "General"
    fatherName: Optional[str] = None
    rollNumber: Optional[str] = None
    contact: Optional[str] = None
    parentContact: Optional[str] = None
    programme: Optional[str] = None
    semester: Optional[int] = None


class UpdateUserBody(BaseModel):
    name: Optional[str] = None
    userId: Optional[str] = None
    password: Optional[str] = None
    email: Optional[EmailStr] = None
    role: Optional[str] = None
    department: Optional[str] = None
    fatherName: Optional[str] = None
    rollNumber: Optional[str] = None
    contact: Optional[str] = None
    parentContact: Optional[str] = None
    programme: Optional[str] = None
    semester: Optional[int] = None
    active: Optional[bool] = None
    reset_lock: Optional[bool] = False


class BulkIds(BaseModel):
    ids: list[str]


def _sanitize(u: dict) -> dict:
    u.pop("password_hash", None)
    u.pop("security_answer_hash", None)
    u.pop("_id", None)
    return u


@router.get("")
async def list_users(
    role: Optional[str] = None,
    department: Optional[str] = None,
    semester: Optional[int] = None,
    q: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    user: dict = Depends(require_roles("admin", "hod")),
):
    db = get_db()
    query: dict = {}
    if role:
        query["role"] = role
    if department:
        query["department"] = department
    if semester is not None:
        query["semester"] = semester
    if q:
        query["$or"] = [
            {"name": {"$regex": q, "$options": "i"}},
            {"email": {"$regex": q, "$options": "i"}},
            {"rollNumber": {"$regex": q, "$options": "i"}},
            {"userId": {"$regex": q, "$options": "i"}},
        ]

    # HODs are scoped to their own department
    if user["role"] == "hod":
        query["department"] = user.get("department")

    total = await db.users.count_documents(query)
    cursor = db.users.find(query, {"_id": 0}).skip((page - 1) * page_size).limit(page_size).sort("name", 1)
    items = [_sanitize(u) async for u in cursor]
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.post("")
async def create_user(body: CreateUserBody, user: dict = Depends(require_roles("admin", "hod"))):
    if body.role not in ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role")
    db = get_db()

    existing = await db.users.find_one({"$or": [{"userId": body.userId}, {"email": body.email.lower()}]})
    if existing:
        raise HTTPException(status_code=409, detail="User ID or email already exists")

    doc = {
        "id": str(uuid.uuid4()),
        "name": body.name,
        "userId": body.userId.strip(),
        "email": body.email.lower(),
        "role": body.role,
        "department": body.department,
        "fatherName": body.fatherName,
        "rollNumber": body.rollNumber,
        "contact": body.contact,
        "parentContact": body.parentContact,
        "programme": body.programme,
        "semester": body.semester,
        "password_hash": hash_password(body.password),
        "first_login": True,
        "active": True,
        "token_version": 0,
        "failed_security_count": 0,
        "failed_security_streak_groups": 0,
        "locked_until": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.users.insert_one(doc)
    return _sanitize(dict(doc))


@router.patch("/{user_id}")
async def update_user(user_id: str, body: UpdateUserBody, actor: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    target = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    updates: dict = {}
    inc: dict = {}

    for f in ["name", "email", "role", "department", "fatherName", "rollNumber", "contact", "parentContact", "programme", "semester", "active"]:
        v = getattr(body, f)
        if v is not None:
            if f == "email":
                v = v.lower()
            if f == "role" and v not in ALLOWED_ROLES:
                raise HTTPException(status_code=400, detail="Invalid role")
            updates[f] = v
    if body.userId:
        dup = await db.users.find_one({"userId": body.userId, "id": {"$ne": user_id}})
        if dup:
            raise HTTPException(status_code=409, detail="User ID already taken")
        updates["userId"] = body.userId.strip()
    if body.password:
        updates["password_hash"] = hash_password(body.password)
        inc["token_version"] = 1  # logout all devices
    if body.reset_lock:
        updates["locked_until"] = None
        updates["failed_security_count"] = 0
        updates["failed_security_streak_groups"] = 0
        updates["active"] = True

    if not updates and not inc:
        raise HTTPException(status_code=400, detail="No fields to update")

    op = {}
    if updates:
        op["$set"] = updates
    if inc:
        op["$inc"] = inc
    await db.users.update_one({"id": user_id}, op)
    after = await db.users.find_one({"id": user_id}, {"_id": 0})
    return _sanitize(after)


@router.delete("/{user_id}")
async def delete_user(user_id: str, actor: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    res = await db.users.delete_one({"id": user_id})
    if not res.deleted_count:
        raise HTTPException(status_code=404, detail="User not found")
    return {"ok": True}


@router.post("/bulk-delete")
async def bulk_delete(body: BulkIds, actor: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    res = await db.users.delete_many({"id": {"$in": body.ids}})
    return {"deleted": res.deleted_count}


@router.post("/bulk-deactivate")
async def bulk_deactivate(body: BulkIds, actor: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    res = await db.users.update_many({"id": {"$in": body.ids}}, {"$set": {"active": False}})
    return {"updated": res.modified_count}


@router.post("/bulk-activate")
async def bulk_activate(body: BulkIds, actor: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    res = await db.users.update_many(
        {"id": {"$in": body.ids}},
        {"$set": {"active": True, "locked_until": None, "failed_security_count": 0, "failed_security_streak_groups": 0}},
    )
    return {"updated": res.modified_count}


# ---- Excel upload -----------------------------------------------------------

REQUIRED_COLS = ["name", "fatherName", "userId", "rollNumber", "contact", "parentContact", "email", "programme", "semester", "password"]


@router.post("/excel-preview")
async def excel_preview(file: UploadFile = File(...), actor: dict = Depends(require_roles("admin", "hod"))):
    """Parse and validate Excel without inserting. Returns rows + errors."""
    content = await file.read()
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Unable to read Excel file: {e}")
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise HTTPException(status_code=400, detail="Empty file")

    headers = [str(h).strip() if h is not None else "" for h in rows[0]]
    missing = [c for c in REQUIRED_COLS if c not in headers]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing columns: {', '.join(missing)}")

    col_idx = {h: i for i, h in enumerate(headers)}
    parsed = []
    errors = []
    for ri, row in enumerate(rows[1:], start=2):
        if all(v is None or str(v).strip() == "" for v in row):
            continue
        r = {c: (row[col_idx[c]] if col_idx[c] < len(row) else None) for c in REQUIRED_COLS}
        # Basic validation
        row_errs = []
        for c in ["name", "userId", "email", "password"]:
            if r.get(c) in (None, ""):
                row_errs.append(f"{c} is required")
        if r.get("email") and "@" not in str(r["email"]):
            row_errs.append("email invalid")
        parsed.append({"row": ri, "data": r, "errors": row_errs})
        if row_errs:
            errors.append({"row": ri, "errors": row_errs})

    return {"total": len(parsed), "errors": errors, "rows": parsed}


@router.post("/excel-commit")
async def excel_commit(
    file: UploadFile = File(...),
    department: str = Query("General"),
    actor: dict = Depends(require_roles("admin", "hod")),
):
    """Parse Excel and bulk-insert students. Skips duplicates."""
    content = await file.read()
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    headers = [str(h).strip() if h is not None else "" for h in rows[0]]
    missing = [c for c in REQUIRED_COLS if c not in headers]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing columns: {', '.join(missing)}")
    col_idx = {h: i for i, h in enumerate(headers)}

    db = get_db()
    inserted, skipped, errors = 0, 0, []
    for ri, row in enumerate(rows[1:], start=2):
        if all(v is None or str(v).strip() == "" for v in row):
            continue
        r = {c: (row[col_idx[c]] if col_idx[c] < len(row) else None) for c in REQUIRED_COLS}
        try:
            uid = str(r["userId"]).strip()
            email = str(r["email"]).strip().lower()
            dup = await db.users.find_one({"$or": [{"userId": uid}, {"email": email}]})
            if dup:
                skipped += 1
                continue
            doc = {
                "id": str(uuid.uuid4()),
                "name": str(r["name"]).strip(),
                "fatherName": str(r.get("fatherName") or "").strip(),
                "userId": uid,
                "rollNumber": str(r.get("rollNumber") or "").strip(),
                "contact": str(r.get("contact") or "").strip(),
                "parentContact": str(r.get("parentContact") or "").strip(),
                "email": email,
                "programme": str(r.get("programme") or "").strip(),
                "semester": int(r["semester"]) if r.get("semester") else None,
                "password_hash": hash_password(str(r["password"])),
                "role": "student",
                "department": department,
                "first_login": True,
                "active": True,
                "token_version": 0,
                "failed_security_count": 0,
                "failed_security_streak_groups": 0,
                "locked_until": None,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            await db.users.insert_one(doc)
            inserted += 1
        except Exception as e:
            errors.append({"row": ri, "error": str(e)})

    return {"inserted": inserted, "skipped_duplicates": skipped, "errors": errors}
