"""Lightweight audit log for subject + timetable mutations.

Writes to `db.audit_logs`. Readable by admin (all) and HOD (own dept only).
"""
import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Query
from db import get_db
from auth_utils import require_roles, get_current_user

router = APIRouter(prefix="/audit", tags=["audit"])


async def record(action: str, resource_type: str, resource_id: str, actor: dict,
                 department: Optional[str] = None, diff: Optional[dict] = None):
    """Persist an audit entry. Safe to call from any route after mutation.
    Wrapped in try/except so audit failures never break the caller."""
    import logging
    try:
        db = get_db()
        await db.audit_logs.insert_one({
            "id": str(uuid.uuid4()),
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "actor_id": actor.get("id"),
            "actor_name": actor.get("name"),
            "actor_role": actor.get("role"),
            "department": department,
            "diff": diff or {},
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
    except Exception as e:
        logging.getLogger(__name__).exception("audit record failed: %s", e)


@router.get("")
async def list_audit(
    resource_type: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    user: dict = Depends(require_roles("admin", "hod")),
):
    db = get_db()
    query: dict = {}
    if resource_type:
        query["resource_type"] = resource_type
    if user["role"] == "hod":
        query["department"] = user.get("department")
    cursor = db.audit_logs.find(query, {"_id": 0}).sort("created_at", -1).limit(limit)
    return [a async for a in cursor]
