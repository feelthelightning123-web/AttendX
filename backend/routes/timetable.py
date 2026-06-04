"""Timetable schema (new):
- A slot represents a recurring weekly class assignment.
- Fields: subject_id, teacher_id, day, start_time, end_time, location, branch, semester.
- Created/edited by HOD/Admin only.
- Teachers see only slots where teacher_id == their id.
- Students see only slots for their branch + semester.
- Supports uneven class durations (free-form start/end HH:MM).
"""
import uuid
from datetime import datetime, timezone, date, timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional

from db import get_db
from auth_utils import get_current_user, require_roles
from routes.audit import record as audit_record

router = APIRouter(prefix="/timetable", tags=["timetable"])

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_DAY_INDEX = {d: i for i, d in enumerate(DAYS)}


class SlotBody(BaseModel):
    subject_id: str
    teacher_id: str
    day: str                         # e.g. "monday"
    start_time: str                  # "09:00"
    end_time: str                    # "10:30"  (uneven durations allowed)
    location: str                    # classroom / lab identifier
    branch: str                      # department / branch
    semester: int


def _hydrate(items: list, subs: dict, users: dict) -> list:
    """Attach subject + teacher info for each slot."""
    out = []
    for i in items:
        s = subs.get(i.get("subject_id"))
        t = users.get(i.get("teacher_id"))
        out.append({
            **i,
            "subject_name": s["name"] if s else None,
            "subject_code": s["code"] if s else None,
            "teacher_name": t["name"] if t else i.get("teacher_name"),
        })
    return out


@router.get("")
async def list_slots(
    branch: Optional[str] = None,
    semester: Optional[int] = None,
    teacher_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """
    Role scoping:
    - Teacher: forced to their own teacher_id.
    - Student: forced to their branch + semester.
    - HOD: forced to their department.
    - Admin: free.
    """
    db = get_db()
    query: dict = {}
    if branch:
        query["branch"] = branch
    if semester is not None:
        query["semester"] = semester
    if teacher_id:
        query["teacher_id"] = teacher_id

    if user["role"] == "teacher":
        query["teacher_id"] = user["id"]
    elif user["role"] == "student":
        query["branch"] = user.get("department")
        query["semester"] = user.get("semester")
    elif user["role"] == "hod":
        query["branch"] = user.get("department")

    cursor = db.timetable.find(query, {"_id": 0})
    items = [s async for s in cursor]

    sub_ids = list({s["subject_id"] for s in items if s.get("subject_id")})
    t_ids = list({s["teacher_id"] for s in items if s.get("teacher_id")})
    subs = {s["id"]: s async for s in db.subjects.find({"id": {"$in": sub_ids}}, {"_id": 0})}
    users = {u["id"]: u async for u in db.users.find({"id": {"$in": t_ids}}, {"_id": 0, "password_hash": 0, "security_answer_hash": 0})}
    return _hydrate(items, subs, users)


@router.get("/week")
async def week_view(
    start: Optional[str] = None,
    branch: Optional[str] = None,
    semester: Optional[int] = None,
    teacher_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    """
    Return the timetable slots expanded into real dates for a given week.
    `start` = Monday (ISO date). Defaults to the Monday of the current week.
    """
    if start:
        try:
            week_start = date.fromisoformat(start)
        except Exception:
            raise HTTPException(status_code=400, detail="start must be YYYY-MM-DD")
    else:
        today = date.today()
        week_start = today - timedelta(days=today.weekday())

    slots = await list_slots(branch=branch, semester=semester, teacher_id=teacher_id, user=user)

    # Check holidays for the week
    db = get_db()
    dates = [(week_start + timedelta(days=i)).isoformat() for i in range(7)]
    holidays = [h async for h in db.holidays.find({"date": {"$in": dates}}, {"_id": 0})]
    holiday_map = {h["date"]: h for h in holidays}

    week = []
    for i in range(7):
        d = week_start + timedelta(days=i)
        day_name = DAYS[i] if i < 7 else None
        day_slots = sorted(
            [s for s in slots if s.get("day", "").lower() == day_name],
            key=lambda x: x.get("start_time", ""),
        )
        # tag each slot with its real date
        for s in day_slots:
            s_copy = dict(s)
            s_copy["date"] = d.isoformat()
            s_copy["day_name"] = day_name
            s_copy["is_holiday"] = d.isoformat() in holiday_map
            if s_copy["is_holiday"]:
                s_copy["holiday_reason"] = holiday_map[d.isoformat()].get("description")
            s["_attached"] = s_copy
        week.append({
            "date": d.isoformat(),
            "day_name": day_name,
            "is_holiday": d.isoformat() in holiday_map,
            "holiday_reason": holiday_map.get(d.isoformat(), {}).get("description"),
            "slots": [s["_attached"] for s in day_slots],
        })
    return {"week_start": week_start.isoformat(), "days": week}


@router.post("")
async def add_slot(body: SlotBody, user: dict = Depends(require_roles("admin", "hod"))):
    """Create a new weekly timetable slot. Admin/HOD only."""
    if body.day.lower() not in DAYS:
        raise HTTPException(status_code=400, detail=f"Invalid day. Use one of {DAYS}")
    if body.start_time >= body.end_time:
        raise HTTPException(status_code=400, detail="start_time must be before end_time")

    db = get_db()
    if user["role"] == "hod" and body.branch != user.get("department"):
        raise HTTPException(status_code=403, detail="HOD can only manage timetable in their own department")

    subject = await db.subjects.find_one({"id": body.subject_id}, {"_id": 0})
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    teacher = await db.users.find_one({"id": body.teacher_id, "role": "teacher"}, {"_id": 0})
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found")

    # Overlap check: same teacher, same day, overlapping window
    clash = await db.timetable.find_one({
        "teacher_id": body.teacher_id,
        "day": body.day.lower(),
        "start_time": {"$lt": body.end_time},
        "end_time": {"$gt": body.start_time},
    })
    if clash:
        raise HTTPException(
            status_code=409,
            detail=f"Teacher already has a class {clash['start_time']}-{clash['end_time']} on {clash['day']}",
        )

    doc = {
        "id": str(uuid.uuid4()),
        "subject_id": body.subject_id,
        "teacher_id": body.teacher_id,
        "teacher_name": teacher["name"],
        "day": body.day.lower(),
        "start_time": body.start_time,
        "end_time": body.end_time,
        "location": body.location,
        "branch": body.branch,
        "semester": body.semester,
        # kept for backwards compat with prior queries
        "department": body.branch,
        "room": body.location,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "created_by": user["id"],
    }
    await db.timetable.insert_one(doc)
    doc.pop("_id", None)
    await audit_record("create", "timetable", doc["id"], user, department=doc["branch"],
                       diff={"day": doc["day"], "start": doc["start_time"], "end": doc["end_time"], "subject_id": doc["subject_id"], "teacher_id": doc["teacher_id"]})
    return doc


@router.patch("/{slot_id}")
async def update_slot(slot_id: str, body: SlotBody, user: dict = Depends(require_roles("admin", "hod"))):
    """Edit a timetable slot. Admin/HOD only; HOD scoped to their branch."""
    db = get_db()
    existing = await db.timetable.find_one({"id": slot_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Slot not found")
    if user["role"] == "hod" and existing.get("branch") != user.get("department"):
        raise HTTPException(status_code=403, detail="Not allowed outside your department")
    if body.start_time >= body.end_time:
        raise HTTPException(status_code=400, detail="start_time must be before end_time")

    updates = {
        "subject_id": body.subject_id,
        "teacher_id": body.teacher_id,
        "day": body.day.lower(),
        "start_time": body.start_time,
        "end_time": body.end_time,
        "location": body.location,
        "branch": body.branch,
        "semester": body.semester,
        "department": body.branch,
        "room": body.location,
    }
    await db.timetable.update_one({"id": slot_id}, {"$set": updates})
    await audit_record("update", "timetable", slot_id, user, department=body.branch,
                       diff={"before_day": existing.get("day"), "after_day": updates["day"],
                             "before_time": f"{existing.get('start_time')}-{existing.get('end_time')}",
                             "after_time": f"{updates['start_time']}-{updates['end_time']}"})
    return {"ok": True}


class MoveDayBody(BaseModel):
    day: str


@router.patch("/{slot_id}/day")
async def move_slot_day(slot_id: str, body: MoveDayBody, user: dict = Depends(require_roles("admin", "hod"))):
    """Quick drag-drop move: just change the weekday of a slot (time stays)."""
    if body.day.lower() not in DAYS:
        raise HTTPException(status_code=400, detail=f"Invalid day. Use one of {DAYS}")
    db = get_db()
    existing = await db.timetable.find_one({"id": slot_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Slot not found")
    if user["role"] == "hod" and existing.get("branch") != user.get("department"):
        raise HTTPException(status_code=403, detail="Not allowed outside your department")

    # Overlap check on target day
    clash = await db.timetable.find_one({
        "id": {"$ne": slot_id},
        "teacher_id": existing["teacher_id"],
        "day": body.day.lower(),
        "start_time": {"$lt": existing["end_time"]},
        "end_time": {"$gt": existing["start_time"]},
    })
    if clash:
        raise HTTPException(status_code=409, detail=f"Clash with {clash['start_time']}-{clash['end_time']} on {body.day}")

    await db.timetable.update_one({"id": slot_id}, {"$set": {"day": body.day.lower()}})
    await audit_record("update", "timetable", slot_id, user, department=existing.get("branch"),
                       diff={"moved_day_from": existing.get("day"), "moved_day_to": body.day.lower()})
    return {"ok": True, "day": body.day.lower()}


@router.delete("/{slot_id}")
async def delete_slot(slot_id: str, user: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    existing = await db.timetable.find_one({"id": slot_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Slot not found")
    if user["role"] == "hod" and existing.get("branch") != user.get("department"):
        raise HTTPException(status_code=403, detail="Not allowed outside your department")
    await db.timetable.delete_one({"id": slot_id})
    await audit_record("delete", "timetable", slot_id, user, department=existing.get("branch"),
                       diff={"day": existing.get("day"), "time": f"{existing.get('start_time')}-{existing.get('end_time')}"})
    return {"ok": True}
