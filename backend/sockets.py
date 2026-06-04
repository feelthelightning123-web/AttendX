"""Socket.IO server for real-time push notifications.

- Rooms are keyed by user id ("user:<id>"), role ("role:<role>"),
  department ("dept:<name>"), and "global".
- The same `emit_alert` helper is used by REST routes when an alert is created
  so front-end clients receive instant toasts without polling.
"""
import logging
import os
import socketio
from auth_utils import decode_token

logger = logging.getLogger(__name__)

sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins="*",
    logger=False,
    engineio_logger=False,
)


@sio.event
async def connect(sid, environ, auth):
    """Authenticate via JWT (sent as auth={'token': '...'}) and join rooms."""
    token = (auth or {}).get("token")
    if not token:
        logger.info("socket connect refused: no token")
        return False
    try:
        payload = decode_token(token)
    except Exception as e:
        logger.info("socket connect refused: %s", e)
        return False
    if payload.get("type") != "access":
        return False

    # Attach user info to session
    from db import get_db
    db = get_db()
    user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0})
    if not user:
        return False

    await sio.save_session(sid, {"user_id": user["id"], "role": user["role"], "department": user.get("department")})
    await sio.enter_room(sid, f"user:{user['id']}")
    await sio.enter_room(sid, f"role:{user['role']}")
    if user.get("department"):
        await sio.enter_room(sid, f"dept:{user['department']}")
    await sio.enter_room(sid, "global")
    logger.info("socket connected sid=%s user=%s", sid, user["userId"])
    return True


@sio.event
async def disconnect(sid):
    logger.info("socket disconnected sid=%s", sid)


async def emit_alert(alert: dict):
    """Push a newly-created alert to the right socket rooms."""
    scope = alert.get("scope", "global")
    target = alert.get("target")
    try:
        if scope == "global":
            await sio.emit("alert:new", alert, room="global")
        elif scope == "user" and target:
            await sio.emit("alert:new", alert, room=f"user:{target}")
        elif scope == "role" and target:
            await sio.emit("alert:new", alert, room=f"role:{target}")
        elif scope == "department" and target:
            await sio.emit("alert:new", alert, room=f"dept:{target}")
    except Exception as e:
        logger.exception("emit_alert failed: %s", e)
