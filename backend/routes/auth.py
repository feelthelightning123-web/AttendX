"""Authentication routes: login, logout, me, refresh, first-login, forgot-password, account settings."""
import uuid
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, HTTPException, Depends, Response, Request
from pydantic import BaseModel, Field
from typing import Optional

from db import get_db
from auth_utils import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])


# ---- Pydantic models --------------------------------------------------------

class LoginBody(BaseModel):
    userId: str
    password: str


class SetSecurityBody(BaseModel):
    question: str = Field(min_length=3)
    answer: str = Field(min_length=2)
    new_password: Optional[str] = None  # optional password change at first login


class ForgotStartBody(BaseModel):
    userId: str


class ForgotVerifyBody(BaseModel):
    userId: str
    answer: str


class ForgotResetBody(BaseModel):
    userId: str
    answer: str
    new_password: str = Field(min_length=6)


class ChangePasswordBody(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6)


class ChangeUserIdBody(BaseModel):
    current_password: str
    new_userId: str = Field(min_length=3)


# ---- Helpers ----------------------------------------------------------------

def _public_user(u: dict) -> dict:
    u = dict(u)
    u.pop("password_hash", None)
    u.pop("security_answer_hash", None)
    u.pop("_id", None)
    return u


def _compute_lockout_minutes(streak_groups: int) -> int:
    """Each completed group of 3 wrong attempts doubles the lockout: 2^k minutes, capped at 24h."""
    if streak_groups <= 0:
        return 0
    minutes = 2 ** streak_groups
    return min(minutes, 24 * 60)


# ---- Routes -----------------------------------------------------------------

@router.post("/login")
async def login(body: LoginBody, response: Response):
    """Authenticate by userId + password. On first login, front-end redirects to set security question."""
    db = get_db()
    user = await db.users.find_one({"userId": body.userId.strip()}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="Invalid user ID or password")

    if not user.get("active", True):
        raise HTTPException(
            status_code=403,
            detail=f"Account deactivated. Contact {user.get('department', 'your department')} admin.",
        )

    if not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid user ID or password")

    access = create_access_token(user["id"], user["role"], user.get("token_version", 0))
    refresh = create_refresh_token(user["id"], user.get("token_version", 0))

    response.set_cookie("access_token", access, httponly=True, samesite="lax", max_age=60 * 60 * 12, path="/")
    response.set_cookie("refresh_token", refresh, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 7, path="/")

    pub = _public_user(user)
    return {"user": pub, "access_token": access, "refresh_token": refresh}


@router.post("/logout")
async def logout(response: Response, _user: dict = Depends(get_current_user)):
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")
    return {"ok": True}


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return user


@router.post("/refresh")
async def refresh(request: Request, response: Response):
    """Issue a new access token using the refresh cookie. Keeps the user logged in."""
    from fastapi import Request as _  # keep import resolved
    token = request.cookies.get("refresh_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(status_code=401, detail="No refresh token")
    try:
        from auth_utils import decode_token
        payload = decode_token(token)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Wrong token type")

    db = get_db()
    user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0})
    if not user or not user.get("active", True):
        raise HTTPException(status_code=401, detail="User not found / deactivated")
    # Token-version guard: password change invalidates old refresh tokens too.
    if user.get("token_version", 0) != payload.get("tv", 0):
        raise HTTPException(status_code=401, detail="Session invalidated")

    access = create_access_token(user["id"], user["role"], user.get("token_version", 0))
    response.set_cookie("access_token", access, httponly=True, samesite="lax",
                        max_age=60 * 60 * 12, path="/")
    return {"access_token": access}


@router.post("/first-login/set-security")
async def set_security_question(body: SetSecurityBody, user: dict = Depends(get_current_user)):
    """Set security Q&A on first login. Required before accessing dashboards."""
    db = get_db()
    updates = {
        "security_question": body.question.strip(),
        "security_answer_hash": hash_password(body.answer.strip().lower()),
        "first_login": False,
    }
    if body.new_password:
        updates["password_hash"] = hash_password(body.new_password)
    await db.users.update_one({"id": user["id"]}, {"$set": updates})
    return {"ok": True}


@router.post("/forgot/start")
async def forgot_start(body: ForgotStartBody):
    """Returns the security question for a user (if any) and lockout status."""
    db = get_db()
    u = await db.users.find_one({"userId": body.userId.strip()}, {"_id": 0})
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    if not u.get("security_question"):
        raise HTTPException(status_code=400, detail="No security question set. Contact admin.")

    now = datetime.now(timezone.utc)
    locked_until = u.get("locked_until")
    if locked_until:
        try:
            lu = datetime.fromisoformat(locked_until) if isinstance(locked_until, str) else locked_until
            if lu > now:
                remaining = int((lu - now).total_seconds() // 60) + 1
                raise HTTPException(status_code=423, detail=f"Account locked. Try after {remaining} minutes.")
        except HTTPException:
            raise
        except Exception:
            pass

    return {
        "userId": u["userId"],
        "name": u.get("name"),
        "department": u.get("department"),
        "security_question": u["security_question"],
    }


@router.post("/forgot/verify")
async def forgot_verify(body: ForgotVerifyBody):
    """Verify the security answer. Tracks failed attempts and applies 2^k lockout."""
    db = get_db()
    u = await db.users.find_one({"userId": body.userId.strip()}, {"_id": 0})
    if not u:
        raise HTTPException(status_code=404, detail="User not found")

    now = datetime.now(timezone.utc)
    lu = u.get("locked_until")
    if lu:
        try:
            lu_dt = datetime.fromisoformat(lu) if isinstance(lu, str) else lu
            if lu_dt > now:
                remaining = int((lu_dt - now).total_seconds() // 60) + 1
                raise HTTPException(status_code=423, detail=f"Account locked. Try after {remaining} minutes.")
        except HTTPException:
            raise
        except Exception:
            pass

    if not u.get("security_answer_hash"):
        raise HTTPException(status_code=400, detail="No security answer on file")

    ok = verify_password(body.answer.strip().lower(), u["security_answer_hash"])
    if ok:
        await db.users.update_one(
            {"id": u["id"]},
            {"$set": {"failed_security_count": 0, "failed_security_streak_groups": 0, "locked_until": None}},
        )
        # issue a short-lived reset token (reusing jwt)
        from auth_utils import create_access_token
        reset = create_access_token(u["id"], "reset", u.get("token_version", 0))
        return {"ok": True, "reset_token": reset}

    # Failed: increment. Every 3 wrongs = new streak group -> lockout 2^k minutes.
    count = u.get("failed_security_count", 0) + 1
    groups = u.get("failed_security_streak_groups", 0)
    updates = {"failed_security_count": count}
    warn = None

    if count % 3 == 0:
        groups += 1
        minutes = _compute_lockout_minutes(groups)
        updates["failed_security_streak_groups"] = groups
        updates["locked_until"] = (now + timedelta(minutes=minutes)).isoformat()
        warn = f"Too many failed attempts. Locked for {minutes} minutes. Repeated failures may deactivate your account - contact {u.get('department', 'department')} admin."
        # After 24h cap hit, permanently deactivate
        if minutes >= 24 * 60:
            updates["active"] = False
            warn = f"Account deactivated due to repeated failures. Please contact {u.get('department','department')} admin."
    else:
        warn = "Incorrect answer. Warning: 3 wrong attempts in a row will temporarily lock your account."

    await db.users.update_one({"id": u["id"]}, {"$set": updates})
    raise HTTPException(status_code=401, detail=warn)


@router.post("/forgot/reset")
async def forgot_reset(body: ForgotResetBody):
    """Reset password after verifying security answer (one combined step for simplicity)."""
    # Reuse verify logic
    db = get_db()
    u = await db.users.find_one({"userId": body.userId.strip()}, {"_id": 0})
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    if not u.get("security_answer_hash"):
        raise HTTPException(status_code=400, detail="No security answer on file")
    if not verify_password(body.answer.strip().lower(), u["security_answer_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect security answer")
    await db.users.update_one(
        {"id": u["id"]},
        {
            "$set": {
                "password_hash": hash_password(body.new_password),
                "failed_security_count": 0,
                "failed_security_streak_groups": 0,
                "locked_until": None,
            },
            "$inc": {"token_version": 1},
        },
    )
    return {"ok": True}


@router.post("/change-password")
async def change_password(body: ChangePasswordBody, user: dict = Depends(get_current_user)):
    db = get_db()
    full = await db.users.find_one({"id": user["id"]}, {"_id": 0})
    if not verify_password(body.current_password, full["password_hash"]):
        raise HTTPException(status_code=401, detail="Current password is incorrect")
    await db.users.update_one(
        {"id": user["id"]},
        {"$set": {"password_hash": hash_password(body.new_password)}, "$inc": {"token_version": 1}},
    )
    return {"ok": True, "message": "Password changed. Please login again on other devices."}


@router.post("/change-userid")
async def change_userid(body: ChangeUserIdBody, user: dict = Depends(get_current_user)):
    db = get_db()
    full = await db.users.find_one({"id": user["id"]}, {"_id": 0})
    if not verify_password(body.current_password, full["password_hash"]):
        raise HTTPException(status_code=401, detail="Current password is incorrect")

    new_uid = body.new_userId.strip()
    existing = await db.users.find_one({"userId": new_uid})
    if existing:
        raise HTTPException(status_code=409, detail="That user ID is already taken")

    await db.users.update_one({"id": user["id"]}, {"$set": {"userId": new_uid}})
    return {"ok": True, "userId": new_uid}
