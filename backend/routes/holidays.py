"""Holiday management."""
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional

from db import get_db
from auth_utils import get_current_user, require_roles

router = APIRouter(prefix="/holidays", tags=["holidays"])


class HolidayBody(BaseModel):
    date: str  # YYYY-MM-DD
    description: str
    department: Optional[str] = None


@router.get("")
async def list_holidays(user: dict = Depends(get_current_user)):
    db = get_db()
    cursor = db.holidays.find({}, {"_id": 0}).sort("date", 1)
    return [h async for h in cursor]


@router.post("")
async def add_holiday(body: HolidayBody, user: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    existing = await db.holidays.find_one({"date": body.date, "department": body.department})
    if existing:
        raise HTTPException(status_code=409, detail="Holiday already exists")
    doc = {
        "id": str(uuid.uuid4()),
        "date": body.date,
        "description": body.description,
        "department": body.department,
        "created_by": user["id"],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.holidays.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.delete("/{holiday_id}")
async def delete_holiday(holiday_id: str, user: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    res = await db.holidays.delete_one({"id": holiday_id})
    if not res.deleted_count:
        raise HTTPException(status_code=404, detail="Holiday not found")
    return {"ok": True}
