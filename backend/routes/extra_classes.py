"""Extra class scheduling."""
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional

from db import get_db
from auth_utils import get_current_user, require_roles

router = APIRouter(prefix="/extra-classes", tags=["extra-classes"])


class ExtraBody(BaseModel):
    subject_id: str
    date: str
    start_time: str
    end_time: str
    reason: Optional[str] = None
    room: Optional[str] = None


@router.get("")
async def list_extras(user: dict = Depends(get_current_user)):
    db = get_db()
    query: dict = {}
    if user["role"] == "teacher":
        query["teacher_id"] = user["id"]
    cursor = db.extra_classes.find(query, {"_id": 0}).sort("date", 1)
    return [e async for e in cursor]


@router.post("")
async def schedule(body: ExtraBody, user: dict = Depends(require_roles("teacher", "hod", "admin"))):
    db = get_db()
    subj = await db.subjects.find_one({"id": body.subject_id}, {"_id": 0})
    if not subj:
        raise HTTPException(status_code=404, detail="Subject not found")
    # No holidays
    holiday = await db.holidays.find_one({"date": body.date})
    if holiday:
        raise HTTPException(status_code=400, detail=f"Cannot schedule extra class on holiday ({holiday.get('description','')})")
    # No duplicate slot
    dup = await db.extra_classes.find_one({"subject_id": body.subject_id, "date": body.date, "start_time": body.start_time})
    if dup:
        raise HTTPException(status_code=409, detail="Extra class already exists at this time")

    doc = {
        "id": str(uuid.uuid4()),
        "subject_id": body.subject_id,
        "subject_name": subj["name"],
        "teacher_id": user["id"],
        "date": body.date,
        "start_time": body.start_time,
        "end_time": body.end_time,
        "reason": body.reason,
        "room": body.room,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.extra_classes.insert_one(doc)
    doc.pop("_id", None)

    # Notify enrolled students
    for sid in subj.get("students", []):
        await db.alerts.insert_one({
            "id": str(uuid.uuid4()),
            "title": "Extra Class Scheduled",
            "message": f"Extra class for {subj['name']} on {body.date} at {body.start_time}",
            "scope": "user",
            "target": sid,
            "severity": "info",
            "created_by": user["id"],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "read_by": [],
        })
    return doc


@router.delete("/{extra_id}")
async def delete_extra(extra_id: str, user: dict = Depends(require_roles("teacher", "hod", "admin"))):
    db = get_db()
    res = await db.extra_classes.delete_one({"id": extra_id})
    if not res.deleted_count:
        raise HTTPException(status_code=404, detail="Extra class not found")
    return {"ok": True}
