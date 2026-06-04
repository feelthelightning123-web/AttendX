"""Authentication utilities: password hashing, JWT tokens, FastAPI dependencies."""
import os
import bcrypt
import jwt
from datetime import datetime, timezone, timedelta
from fastapi import Request, HTTPException, Depends
from db import get_db

JWT_ALGORITHM = "HS256"
ACCESS_TTL_MIN = 60 * 12  # 12 hours for convenience in a college tool
REFRESH_TTL_DAYS = 7


# ---- PASSWORD HASHING -------------------------------------------------------

def hash_password(password: str) -> str:
    """Bcrypt hash a plain-text password."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plain-text password against a bcrypt hash."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


# ---- JWT --------------------------------------------------------------------

def _secret() -> str:
    return os.environ["JWT_SECRET"]


def create_access_token(user_id: str, role: str, token_version: int) -> str:
    payload = {
        "sub": user_id,
        "role": role,
        "tv": token_version,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TTL_MIN),
        "type": "access",
    }
    return jwt.encode(payload, _secret(), algorithm=JWT_ALGORITHM)


def create_refresh_token(user_id: str, token_version: int) -> str:
    payload = {
        "sub": user_id,
        "tv": token_version,
        "exp": datetime.now(timezone.utc) + timedelta(days=REFRESH_TTL_DAYS),
        "type": "refresh",
    }
    return jwt.encode(payload, _secret(), algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, _secret(), algorithms=[JWT_ALGORITHM])


# ---- DEPENDENCIES -----------------------------------------------------------

async def get_current_user(request: Request) -> dict:
    """Resolve current user from Authorization Bearer token or cookie."""
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        payload = decode_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")

    db = get_db()
    user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    # token_version invalidation ("logout from all devices")
    if user.get("token_version", 0) != payload.get("tv", 0):
        raise HTTPException(status_code=401, detail="Session has been invalidated")

    if not user.get("active", True):
        raise HTTPException(status_code=403, detail="Account is deactivated. Contact admin.")

    user.pop("password_hash", None)
    user.pop("security_answer_hash", None)
    return user


def require_roles(*roles: str):
    """Return a dependency that enforces one of the given roles."""
    async def _dep(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return _dep


async def require_first_login_complete(user: dict = Depends(get_current_user)) -> dict:
    """Block dashboard access until the user has set a security question."""
    if user.get("first_login", True):
        raise HTTPException(status_code=428, detail="First login: security question required")
    return user
