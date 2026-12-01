"""Mobile dashboard: view TA'AL accounts. Users only see accounts linked to their organization."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import TaalAccountLink, User
from ..security import check_org_access, get_current_user, require_platform_admin
from ..services import get_org_or_404, log_admin
from ..taal import connector

router = APIRouter(prefix="/api", tags=["taal"])


class LinkBody(BaseModel):
    taal_account_id: str


def _allowed_ids(user: User, db: Session) -> set[str] | None:
    """None means every site (platform admins). Otherwise the sites TA'AL itself assigns this editor (refreshed at
    each sign-in), plus any linked to the user's organization in the hub."""
    if user.role == "platform_admin":
        return None
    own = set(user.taal_site_ids or [])
    if user.org_id is None:
        return own
    return own | set(db.scalars(select(TaalAccountLink.taal_account_id).where(TaalAccountLink.org_id == user.org_id)))


def _summary(a: dict) -> dict:
    out = {k: a[k] for k in ("id", "name", "status", "plan", "region", "seats_total", "seats_active", "last_active_at")}
    return out | {"tasks_completed_7d": a.get("metrics", {}).get("tasks_completed_7d", 0)}


def _unavailable(exc: connector.TaalUnavailable):
    raise HTTPException(502, str(exc))


@router.get("/taal/status")
def taal_status(user: User = Depends(get_current_user)):
    s = get_settings()
    return {"mode": "live", "configured": bool(s.taal_api_base_url and (s.taal_api_token or (s.taal_login_name and s.taal_login_password))),
            "read_only": True}


@router.get("/taal/accounts")
def accounts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        data, meta = connector.list_accounts()
    except connector.TaalUnavailable as exc:
        _unavailable(exc)
    allowed = _allowed_ids(user, db)
    visible = [a for a in data if allowed is None or a["id"] in allowed]
    return {**meta, "accounts": [_summary(a) for a in visible]}


@router.get("/taal/accounts/{account_id}")
def account_detail(account_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    allowed = _allowed_ids(user, db)
    if allowed is not None and account_id not in allowed:
        raise HTTPException(404, "Not found.")  # same answer as a missing account
    try:
        account, meta = connector.get_account(account_id)
    except connector.TaalUnavailable as exc:
        _unavailable(exc)
    if not account:
        raise HTTPException(404, "Not found.")
    return {**meta, "account": account}


@router.get("/orgs/{org_id}/taal-links")
def links(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    return [{"id": l.id, "taal_account_id": l.taal_account_id}
            for l in db.scalars(select(TaalAccountLink).where(TaalAccountLink.org_id == org_id))]


@router.post("/orgs/{org_id}/taal-links", status_code=201)
def add_link(org_id: int, body: LinkBody, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    get_org_or_404(db, org_id)
    account_id = body.taal_account_id.strip()
    if not account_id:
        raise HTTPException(422, "Enter a TA'AL account id.")
    if db.scalar(select(TaalAccountLink.id).where(TaalAccountLink.org_id == org_id,
                                                  TaalAccountLink.taal_account_id == account_id)):
        raise HTTPException(409, "Already linked.")
    link = TaalAccountLink(org_id=org_id, taal_account_id=account_id)
    db.add(link)
    log_admin(db, user, org_id, "link_taal_account", account_id)
    db.commit()
    return {"id": link.id, "taal_account_id": account_id}


@router.delete("/orgs/{org_id}/taal-links/{link_id}")
def remove_link(org_id: int, link_id: int, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    link = db.get(TaalAccountLink, link_id)
    if not link or link.org_id != org_id:
        raise HTTPException(404, "Not found.")
    db.delete(link)
    log_admin(db, user, org_id, "unlink_taal_account", link.taal_account_id)
    db.commit()
    return {"ok": True}
