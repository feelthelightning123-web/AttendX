"""Mocked Twilio SMS service.
Logs messages to stdout + stores each send in MongoDB (`sms_logs`) so the admin
can audit what would have been sent. When real Twilio credentials are added
(TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN / TWILIO_FROM_NUMBER), flip `is_real()`
to use the real client.
"""
import logging
import os
import uuid
from datetime import datetime, timezone
from db import get_db

logger = logging.getLogger(__name__)


def is_real() -> bool:
    return bool(
        os.environ.get("TWILIO_ACCOUNT_SID")
        and os.environ.get("TWILIO_AUTH_TOKEN")
        and os.environ.get("TWILIO_FROM_NUMBER")
    )


async def send_sms(to: str | None, body: str, context: dict | None = None) -> dict:
    """Send (or mock-send) an SMS. Always returns the log entry."""
    now = datetime.now(timezone.utc).isoformat()
    entry = {
        "id": str(uuid.uuid4()),
        "to": to or "<missing>",
        "body": body,
        "mocked": not is_real(),
        "status": "mocked" if not is_real() else "sent",
        "context": context or {},
        "created_at": now,
    }

    if not to:
        entry["status"] = "skipped_no_number"
        logger.warning("[SMS-MOCK] Skipped: no parent contact. body=%r", body)
    else:
        logger.info("[SMS-MOCK] to=%s | %s", to, body)

    # Persist so admin can view in audit UI later
    try:
        db = get_db()
        await db.sms_logs.insert_one(entry)
    except Exception as e:
        logger.exception("Failed to persist SMS log: %s", e)
    return entry


async def notify_low_attendance(student: dict, subject_name: str, percentage: float, critical: bool):
    """Nudge parent when student drops below 75% in a subject."""
    parent = student.get("parentContact") or student.get("contact")
    tier = "CRITICAL" if critical else "Low"
    body = (
        f"Attenzo alert: {student.get('name')} ({student.get('rollNumber') or student.get('userId')}) "
        f"attendance in {subject_name} is {percentage:.1f}% — {tier}. "
        f"Please review with the student."
    )
    return await send_sms(parent, body, {
        "type": "low_attendance",
        "student_id": student.get("id"),
        "subject": subject_name,
        "percentage": percentage,
        "critical": critical,
    })
