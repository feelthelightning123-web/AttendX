"""Alerts & announcements."""
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional

from db import get_db
from auth_utils import get_current_user, require_roles
from sockets import emit_alert

router = APIRouter(prefix="/alerts", tags=["alerts"])


class AnnounceBody(BaseModel):
    title: str
    message: str
    scope: str  # global | department | role | user
    target: Optional[str] = None  # department name, role name, or user id
    severity: str = "info"  # info | warning | critical
    expires_at: Optional[str] = None


@router.get("")
async def list_alerts(user: dict = Depends(get_current_user)):
    db = get_db()
    now = datetime.now(timezone.utc).isoformat()
    query = {
        "$or": [
            {"scope": "global"},
            {"scope": "user", "target": user["id"]},
            {"scope": "role", "target": user["role"]},
            {"scope": "department", "target": user.get("department")},
        ]
    }
    cursor = db.alerts.find(query, {"_id": 0}).sort("created_at", -1).limit(200)
    items = [a async for a in cursor]
    # Filter expired
    items = [a for a in items if not a.get("expires_at") or a["expires_at"] > now]
    for a in items:
        a["read"] = user["id"] in a.get("read_by", [])
    return items


@router.post("")
async def create_announcement(body: AnnounceBody, user: dict = Depends(require_roles("admin", "hod", "teacher"))):
    if body.scope not in ("global", "department", "role", "user"):
        raise HTTPException(status_code=400, detail="Invalid scope")
    if body.scope != "global" and not body.target:
        raise HTTPException(status_code=400, detail=f"target required for scope={body.scope}")
    db = get_db()
    # HOD can only announce to their own department
    if user["role"] == "hod" and body.scope == "department":
        body.target = user.get("department")

    doc = {
        "id": str(uuid.uuid4()),
        "title": body.title,
        "message": body.message,
        "scope": body.scope,
        "target": body.target,
        "severity": body.severity,
        "created_by": user["id"],
        "created_by_name": user["name"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "expires_at": body.expires_at,
        "read_by": [],
    }
    await db.alerts.insert_one(doc)
    doc.pop("_id", None)
    await emit_alert(doc)
    return doc


@router.post("/{alert_id}/read")
async def mark_read(alert_id: str, user: dict = Depends(get_current_user)):
    db = get_db()
    await db.alerts.update_one({"id": alert_id}, {"$addToSet": {"read_by": user["id"]}})
    return {"ok": True}


@router.delete("/{alert_id}")
async def delete_alert(alert_id: str, user: dict = Depends(require_roles("admin", "hod"))):
    db = get_db()
    res = await db.alerts.delete_one({"id": alert_id})
    if not res.deleted_count:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"ok": True}
