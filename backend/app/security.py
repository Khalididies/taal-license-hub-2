import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import User

COOKIE_NAME = "session"
SESSION_HOURS = 8
MIN_PASSWORD_LENGTH = 10
_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), _ITERATIONS).hex()
    return f"pbkdf2${_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        _, iterations, salt, digest = stored.split("$")
        check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations)).hex()
    except ValueError:
        return False
    return hmac.compare_digest(check, digest)


def validate_password_rule(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(422, f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)  # 32 random bytes


def create_session_token(user: User) -> str:
    payload = {"sub": str(user.id), "exp": datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)}
    return jwt.encode(payload, get_settings().jwt_secret, algorithm="HS256")


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    x_dev_user: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> User:
    settings = get_settings()
    if x_dev_user and settings.allow_dev_header and not settings.is_production:
        user = db.scalar(select(User).where(User.email == x_dev_user, User.active.is_(True)))
        if user:
            return user
        raise HTTPException(401, "Unknown dev user.")

    token = request.cookies.get(COOKIE_NAME)
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not token:
        raise HTTPException(401, "Not signed in.")
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Session expired. Please sign in again.")
    if not user or not user.active:
        raise HTTPException(401, "Account is not active.")
    return user


def require_platform_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "platform_admin":
        raise HTTPException(403, "TA'AL staff only.")
    return user


def check_org_access(user: User, org_id: int) -> None:
    """Platform admins see every organization. Everyone else sees only their own."""
    if user.role == "platform_admin":
        return
    if user.org_id != org_id:
        raise HTTPException(404, "Not found.")  # 404, so one customer cannot probe for another


def require_org_manager(user: User, org_id: int) -> None:
    """Platform admins and org admins may change things. Job coaches are limited."""
    check_org_access(user, org_id)
    if user.role not in ("platform_admin", "org_admin"):
        raise HTTPException(403, "Org admin access required.")


def require_integration_key(x_integration_key: str | None = Header(default=None)) -> None:
    expected = get_settings().integration_api_key
    if not x_integration_key or not hmac.compare_digest(x_integration_key, expected):
        raise HTTPException(401, "Invalid integration key.")
