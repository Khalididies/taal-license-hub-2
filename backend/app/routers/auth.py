from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import LoginAttempt, Organization, PasswordToken, User, utcnow
from ..security import (
    COOKIE_NAME, SESSION_HOURS, create_session_token, get_current_user, hash_password, hash_token,
    new_token, require_org_manager, validate_password_rule, verify_password,
)
from ..services import log_admin

router = APIRouter(prefix="/api", tags=["auth"])

MAX_FAILED_ATTEMPTS = 5
WINDOW_MINUTES = 15
INVITE_HOURS = 72
RESET_HOURS = 1


class LoginBody(BaseModel):
    email: str
    password: str


class PasswordBody(BaseModel):
    token: str
    password: str


class EmailBody(BaseModel):
    email: str


def user_json(user: User, db: Session) -> dict:
    org = db.get(Organization, user.org_id) if user.org_id else None
    return {"id": user.id, "email": user.email, "name": user.name, "role": user.role,
            "org_id": user.org_id, "org_name": org.name if org else None}


@router.post("/auth/login")
def login(body: LoginBody, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    window_start = utcnow() - timedelta(minutes=WINDOW_MINUTES)
    failures = db.scalars(
        select(LoginAttempt).where(LoginAttempt.email == email, LoginAttempt.succeeded.is_(False),
                                   LoginAttempt.at >= window_start).order_by(LoginAttempt.at)
    ).all()
    if len(failures) >= MAX_FAILED_ATTEMPTS:
        unlock_at = failures[-MAX_FAILED_ATTEMPTS].at + timedelta(minutes=WINDOW_MINUTES)
        minutes = max(1, int((unlock_at - utcnow()).total_seconds() // 60) + 1)
        raise HTTPException(429, f"Too many attempts. Try again in {minutes} minutes.")

    user = db.scalar(select(User).where(User.email == email))
    ok = bool(user and user.active and verify_password(body.password, user.password_hash))
    db.add(LoginAttempt(email=email, succeeded=ok))
    db.commit()
    if not ok:
        raise HTTPException(401, "Email or password is incorrect.")

    token = create_session_token(user)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax",
                        secure=get_settings().cookie_secure, max_age=SESSION_HOURS * 3600, path="/")
    return {"user": user_json(user, db)}


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return user_json(user, db)


def issue_token(db: Session, user: User, purpose: str) -> str:
    """Store only a hash of the token. The raw value goes to the user (and, for now, the server log)."""
    token = new_token()
    hours = INVITE_HOURS if purpose == "invite" else RESET_HOURS
    db.add(PasswordToken(user_id=user.id, token_hash=hash_token(token), purpose=purpose,
                         expires_at=utcnow() + timedelta(hours=hours)))
    db.commit()
    print(f"[email not sent yet] {purpose} link for {user.email}: /set-password?token={token}", flush=True)
    return token


def use_token(db: Session, raw: str, purposes: tuple[str, ...], password: str) -> User:
    validate_password_rule(password)
    row = db.scalar(select(PasswordToken).where(PasswordToken.token_hash == hash_token(raw)))
    if not row or row.purpose not in purposes or row.used_at is not None or row.expires_at < utcnow():
        raise HTTPException(400, "This link is invalid or has expired.")
    user = db.get(User, row.user_id)
    user.password_hash = hash_password(password)
    row.used_at = utcnow()
    db.commit()
    return user


@router.post("/auth/accept-invite")
def accept_invite(body: PasswordBody, db: Session = Depends(get_db)):
    use_token(db, body.token, ("invite",), body.password)
    return {"ok": True}


@router.post("/auth/reset-password")
def reset_password(body: PasswordBody, db: Session = Depends(get_db)):
    use_token(db, body.token, ("reset",), body.password)
    return {"ok": True}


@router.post("/auth/forgot-password")
def forgot_password(body: EmailBody, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower(), User.active.is_(True)))
    if user:
        issue_token(db, user, "reset")
    # Same answer either way, so nobody can test which emails have accounts.
    return {"message": "If that email exists, we sent a link."}


@router.post("/users/{user_id}/resend-invite")
def resend_invite(user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target or target.org_id is None:
        raise HTTPException(404, "Not found.")
    require_org_manager(user, target.org_id)
    issue_token(db, target, "invite")
    log_admin(db, user, target.org_id, "resend_invite", target.email)
    db.commit()
    return {"ok": True}
