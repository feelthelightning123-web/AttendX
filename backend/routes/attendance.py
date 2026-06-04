"""Attendance marking, stats, predictions, recovery."""
import math
import uuid
from datetime import datetime, timezone, date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from db import get_db
from auth_utils import get_current_user, require_roles
from sockets import emit_alert
from services.sms_service import notify_low_attendance

router = APIRouter(prefix="/attendance", tags=["attendance"])


# ---- Models -----------------------------------------------------------------

class MarkEntry(BaseModel):
    student_id: str
    status: str  # present | absent | medical


class MarkBody(BaseModel):
    subject_id: str
    date: str  # YYYY-MM-DD
    entries: list[MarkEntry]


class RecoverBody(BaseModel):
    subject_id: str
    student_id: str
    date: str


VALID_STATUS = {"present", "absent", "medical"}


# ---- Helpers ----------------------------------------------------------------

def _compute_stats(records: list[dict], total_planned: int) -> dict:
    """Compute attendance statistics and predictions."""
    total = len(records)
    present = sum(1 for r in records if r["status"] == "present")
    absent = sum(1 for r in records if r["status"] == "absent")
    medical = sum(1 for r in records if r["status"] == "medical")
    countable = total - medical  # medical classes are excluded from the denominator
    pct = round((present / countable) * 100, 2) if countable else 0.0

    # Safe bunks: given current countable+1 new absent => still >= 75%
    safe_bunks = 0
    if countable > 0 and pct >= 75:
        # x such that present/(countable+x) >= 0.75
        safe_bunks = int((present - 0.75 * countable) / 0.75) if present / (countable + 1) * 100 >= 75 else 0
        safe_bunks = max(safe_bunks, 0)

    # Classes remaining in semester
    remaining = max(0, total_planned - total)

    # Needed classes to reach 75%
    need = 0
    impossible = False
    if pct < 75:
        # (present + y) / (countable + y) >= 0.75 -> y >= (0.75*countable - present)/0.25
        if countable >= 0:
            y = math.ceil(((0.75 * countable) - present) / 0.25)
            y = max(1, y)
            need = y
        if need > remaining:
            impossible = True

    # Final projected if all remaining are present
    projected_if_all_present = round(((present + remaining) / max(1, (countable + remaining))) * 100, 2)

    return {
        "total_marked": total,
        "present": present,
        "absent": absent,
        "medical": medical,
        "percentage": pct,
        "safe_bunks": safe_bunks,
        "classes_remaining": remaining,
        "classes_needed_for_75": need,
        "impossible_to_reach_75": impossible,
        "projected_if_all_present": projected_if_all_present,
        "total_planned": total_planned,
    }


# ---- Mark attendance --------------------------------------------------------

@router.post("/mark")
async def mark_attendance(body: MarkBody, user: dict = Depends(require_roles("teacher", "admin", "hod"))):
    db = get_db()
    subj = await db.subjects.find_one({"id": body.subject_id}, {"_id": 0})
    if not subj:
        raise HTTPException(status_code=404, detail="Subject not found")

    # Don't allow on holidays
    holiday = await db.holidays.find_one({"date": body.date})
    if holiday:
        raise HTTPException(status_code=400, detail=f"{body.date} is marked as a holiday ({holiday.get('description','')})")

    now = datetime.now(timezone.utc).isoformat()
    written = 0
    for e in body.entries:
        if e.status not in VALID_STATUS:
            raise HTTPException(status_code=400, detail=f"Invalid status {e.status}")
        existing = await db.attendance.find_one({
            "subject_id": body.subject_id,
            "student_id": e.student_id,
            "date": body.date,
        })
        if existing:
            await db.attendance.update_one(
                {"id": existing["id"]},
                {"$set": {"status": e.status, "updated_at": now, "marked_by": user["id"]}},
            )
        else:
            doc = {
                "id": str(uuid.uuid4()),
                "subject_id": body.subject_id,
                "student_id": e.student_id,
                "date": body.date,
                "status": e.status,
                "marked_by": user["id"],
                "edited": False,
                "created_at": now,
                "updated_at": now,
            }
            await db.attendance.insert_one(doc)
        written += 1

    # Push alerts for low attendance
    alerts_created = await _check_low_attendance_alerts(db, body.subject_id, [e.student_id for e in body.entries])
    return {"ok": True, "written": written, "low_attendance_alerts": alerts_created}


async def _check_low_attendance_alerts(db, subject_id: str, student_ids: list[str]) -> int:
    subj = await db.subjects.find_one({"id": subject_id}, {"_id": 0})
    if not subj:
        return 0
    total_planned = subj.get("total_planned_classes", 40)
    created = 0
    now = datetime.now(timezone.utc).isoformat()
    for sid in student_ids:
        records = [r async for r in db.attendance.find({"subject_id": subject_id, "student_id": sid}, {"_id": 0})]
        stats = _compute_stats(records, total_planned)
        # Alert when dropping to 78% or below (within 3 absences of 75%) or if impossible
        if stats["percentage"] and stats["percentage"] < 78:
            msg = f"Low attendance in {subj['name']}: {stats['percentage']}%"
            critical = stats["impossible_to_reach_75"]
            if critical:
                msg = f"Critical: Cannot reach 75% in {subj['name']}. Current: {stats['percentage']}%"
            alert_doc = {
                "id": str(uuid.uuid4()),
                "title": "Attendance Alert",
                "message": msg,
                "scope": "user",
                "target": sid,
                "severity": "critical" if critical else "warning",
                "created_by": "system",
                "created_at": now,
                "read_by": [],
            }
            await db.alerts.insert_one(alert_doc)
            alert_doc.pop("_id", None)
            await emit_alert(alert_doc)

            # Nudge parent via SMS (mocked unless Twilio env vars are set).
            # Dedupe: at most one SMS per (student, subject) per calendar day.
            if stats["percentage"] < 75:
                student = await db.users.find_one({"id": sid}, {"_id": 0, "password_hash": 0, "security_answer_hash": 0})
                if student:
                    today_iso = now[:10]
                    already = await db.sms_logs.find_one({
                        "context.type": "low_attendance",
                        "context.student_id": sid,
                        "context.subject": subj["name"],
                        "created_at": {"$gte": today_iso},
                    })
                    if not already:
                        await notify_low_attendance(student, subj["name"], stats["percentage"], critical)
            created += 1
    return created


# ---- Get attendance ---------------------------------------------------------

@router.get("/subject/{subject_id}")
async def get_subject_attendance(
    subject_id: str,
    date_: Optional[str] = Query(None, alias="date"),
    user: dict = Depends(get_current_user),
):
    """Return attendance records. Teachers see all students; students only their own."""
    db = get_db()
    query: dict = {"subject_id": subject_id}
    if date_:
        query["date"] = date_
    if user["role"] == "student":
        query["student_id"] = user["id"]
    cursor = db.attendance.find(query, {"_id": 0}).sort("date", 1)
    return [r async for r in cursor]


@router.get("/student/{student_id}/summary")
async def student_summary(student_id: str, user: dict = Depends(get_current_user)):
    """Per-subject attendance summary for a student with predictions."""
    if user["role"] == "student" and user["id"] != student_id:
        raise HTTPException(status_code=403, detail="Forbidden")
    db = get_db()
    subjects = [s async for s in db.subjects.find({"students": student_id}, {"_id": 0})]
    result = []
    for s in subjects:
        records = [r async for r in db.attendance.find({"subject_id": s["id"], "student_id": student_id}, {"_id": 0})]
        stats = _compute_stats(records, s.get("total_planned_classes", 40))
        result.append({
            "subject_id": s["id"],
            "subject_name": s["name"],
            "subject_code": s["code"],
            "teacher_name": s.get("teacher_name"),
            **stats,
        })
    overall_present = sum(r["present"] for r in result)
    overall_countable = sum(r["total_marked"] - r["medical"] for r in result)
    overall_pct = round((overall_present / overall_countable) * 100, 2) if overall_countable else 0.0
    return {"subjects": result, "overall_percentage": overall_pct}


@router.get("/teacher/insights/{subject_id}")
async def teacher_insights(subject_id: str, user: dict = Depends(require_roles("teacher", "admin", "hod"))):
    """Return low-attendance students and overall trends for a subject."""
    db = get_db()
    subj = await db.subjects.find_one({"id": subject_id}, {"_id": 0})
    if not subj:
        raise HTTPException(status_code=404, detail="Subject not found")
    planned = subj.get("total_planned_classes", 40)

    below_60 = []
    below_75 = []
    trend_by_date: dict = {}
    for sid in subj.get("students", []):
        records = [r async for r in db.attendance.find({"subject_id": subject_id, "student_id": sid}, {"_id": 0})]
        stats = _compute_stats(records, planned)
        student = await db.users.find_one({"id": sid}, {"_id": 0, "password_hash": 0, "security_answer_hash": 0})
        info = {"student": student, **stats}
        if stats["percentage"] < 60 and stats["total_marked"] > 0:
            below_60.append(info)
        elif stats["percentage"] < 75 and stats["total_marked"] > 0:
            below_75.append(info)
        for r in records:
            d = r["date"]
            trend_by_date.setdefault(d, {"date": d, "present": 0, "absent": 0, "medical": 0})
            trend_by_date[d][r["status"]] += 1

    trend = sorted(trend_by_date.values(), key=lambda x: x["date"])
    return {
        "subject": subj,
        "below_60": below_60,
        "below_75": below_75,
        "trend": trend,
    }


# ---- Recovery ---------------------------------------------------------------

@router.post("/recover")
async def recover(body: RecoverBody, user: dict = Depends(require_roles("teacher", "admin", "hod"))):
    """Convert an absent record to present, but stop once student hits 75%."""
    db = get_db()
    subj = await db.subjects.find_one({"id": body.subject_id}, {"_id": 0})
    if not subj:
        raise HTTPException(status_code=404, detail="Subject not found")
    record = await db.attendance.find_one({
        "subject_id": body.subject_id,
        "student_id": body.student_id,
        "date": body.date,
    })
    if not record:
        raise HTTPException(status_code=404, detail="Attendance record not found")
    if record["status"] != "absent":
        raise HTTPException(status_code=400, detail="Only absent records can be recovered")

    # Check current % - if >=75%, no need
    recs = [r async for r in db.attendance.find({"subject_id": body.subject_id, "student_id": body.student_id}, {"_id": 0})]
    stats = _compute_stats(recs, subj.get("total_planned_classes", 40))
    if stats["percentage"] >= 75:
        raise HTTPException(status_code=400, detail="Student is already at or above 75%. Recovery not needed.")

    await db.attendance.update_one(
        {"id": record["id"]},
        {"$set": {
            "status": "present",
            "edited": True,
            "original_status": "absent",
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "marked_by": user["id"],
        }},
    )
    return {"ok": True}
