"""Organizations, users, departments, workers and seat allocation (Screen 3)."""
import csv
import io

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Department, License, Organization, SeatAssignment, User, Worker, utcnow
from ..security import check_org_access, get_current_user, require_org_manager, require_platform_admin
from ..services import (
    active_assignment_for_worker, assign_seat, default_alert_rules, get_org_or_404, license_status,
    log_admin, log_ada, require_writable_license, seats_used, worker_json,
)
from .auth import issue_token

router = APIRouter(prefix="/api", tags=["organizations"])
MAX_IMPORT_ROWS = 1000


class OrgBody(BaseModel):
    name: str
    country: str = "IL"


class UserBody(BaseModel):
    email: str
    name: str
    role: str = "job_coach"  # org_admin | job_coach


class UserPatch(BaseModel):
    name: str | None = None
    role: str | None = None
    active: bool | None = None


class DepartmentBody(BaseModel):
    name: str
    parent_id: int | None = None


class WorkerBody(BaseModel):
    name: str
    job_role: str | None = None
    department_id: int | None = None
    device_id: str | None = None


class AssignBody(BaseModel):
    worker_id: int


class ReassignBody(BaseModel):
    worker_id: int


class TransferBody(BaseModel):
    department_id: int
    license_id: int | None = None


class ImportBody(BaseModel):
    csv: str


def org_json(org: Organization) -> dict:
    return {"id": org.id, "name": org.name, "country": org.country}


@router.get("/orgs")
def list_orgs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Organization switcher: platform admins see all, everyone else sees their own."""
    if user.role == "platform_admin":
        return [org_json(o) for o in db.scalars(select(Organization).order_by(Organization.name))]
    org = db.get(Organization, user.org_id) if user.org_id else None
    return [org_json(org)] if org else []


@router.post("/orgs", status_code=201)
def create_org(body: OrgBody, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    org = Organization(name=body.name.strip(), country=body.country.upper()[:2])
    db.add(org)
    db.flush()
    default_alert_rules(db, org.id)
    log_admin(db, user, org.id, "create_org", org.name)
    db.commit()
    return org_json(org)


@router.get("/orgs/{org_id}/users")
def list_users(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_org_manager(user, org_id)
    rows = db.scalars(select(User).where(User.org_id == org_id).order_by(User.name))
    taal_auth = get_settings().auth_mode == "taal"  # "pending" = has not signed in with TA'AL yet
    return [{"id": u.id, "email": u.email, "name": u.name, "role": u.role, "active": u.active,
             "invite_pending": (u.taal_editor_id is None) if taal_auth else (u.password_hash is None)} for u in rows]


@router.post("/orgs/{org_id}/users", status_code=201)
def add_user(org_id: int, body: UserBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_org_manager(user, org_id)
    get_org_or_404(db, org_id)
    if body.role not in ("org_admin", "job_coach"):
        raise HTTPException(422, "Role must be org_admin or job_coach.")
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(422, "Enter a valid email address.")
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "That email already has an account.")
    new = User(org_id=org_id, email=email, name=body.name.strip(), role=body.role, password_hash=None)
    db.add(new)
    db.flush()
    log_admin(db, user, org_id, "add_user", email, f"role={body.role}")
    db.commit()
    if get_settings().auth_mode == "taal":
        return {"id": new.id, "email": new.email, "invite_pending": True}  # joins on first TA'AL sign-in with this email
    issue_token(db, new, "invite")  # the invite link is printed in the server log until real email exists
    return {"id": new.id, "email": new.email, "invite_pending": True}


@router.patch("/users/{user_id}")
def edit_user(user_id: int, body: UserPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target or target.org_id is None:
        raise HTTPException(404, "Not found.")
    require_org_manager(user, target.org_id)
    changes = []
    if body.name is not None:
        target.name = body.name.strip()
        changes.append("name")
    if body.role is not None:
        if body.role not in ("org_admin", "job_coach"):
            raise HTTPException(422, "Role must be org_admin or job_coach.")
        target.role = body.role
        changes.append(f"role={body.role}")
    if body.active is not None:
        if target.id == user.id and not body.active:
            raise HTTPException(409, "You cannot deactivate yourself.")
        target.active = body.active
        changes.append(f"active={body.active}")
    log_admin(db, user, target.org_id, "edit_user", target.email, ", ".join(changes))
    db.commit()
    return {"id": target.id, "active": target.active, "role": target.role}


@router.get("/orgs/{org_id}/departments")
def department_tree(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    depts = db.scalars(select(Department).where(Department.org_id == org_id).order_by(Department.name)).all()
    licenses = db.scalars(select(License).where(License.org_id == org_id)).all()
    seat_counts: dict[int, int] = {}
    for lic in licenses:
        if lic.department_id:
            seat_counts[lic.department_id] = seat_counts.get(lic.department_id, 0) + lic.seats
    nodes = {d.id: {"id": d.id, "name": d.name, "parent_id": d.parent_id,
                    "seats": seat_counts.get(d.id, 0), "children": []} for d in depts}
    roots = []
    for node in nodes.values():
        parent = nodes.get(node["parent_id"])
        (parent["children"] if parent else roots).append(node)
    return roots


@router.post("/orgs/{org_id}/departments", status_code=201)
def add_department(org_id: int, body: DepartmentBody, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    require_org_manager(user, org_id)
    if body.parent_id:
        parent = db.get(Department, body.parent_id)
        if not parent or parent.org_id != org_id:
            raise HTTPException(404, "Not found.")
    dept = Department(org_id=org_id, name=body.name.strip(), parent_id=body.parent_id)
    db.add(dept)
    db.flush()
    log_admin(db, user, org_id, "add_department", dept.name)
    db.commit()
    return {"id": dept.id, "name": dept.name}


@router.get("/orgs/{org_id}/workers")
def list_workers(org_id: int, department_id: int | None = None, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Worker-to-seat mapping table."""
    check_org_access(user, org_id)
    query = select(Worker).where(Worker.org_id == org_id).order_by(Worker.name)
    if department_id:
        query = query.where(Worker.department_id == department_id)
    out = []
    for w in db.scalars(query):
        seat = active_assignment_for_worker(db, w.id)
        lic = db.get(License, seat.license_id) if seat else None
        out.append(worker_json(db, w, seat, lic))
    return out


@router.post("/orgs/{org_id}/workers", status_code=201)
def add_worker(org_id: int, body: WorkerBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_org_manager(user, org_id)
    if body.department_id:
        dept = db.get(Department, body.department_id)
        if not dept or dept.org_id != org_id:
            raise HTTPException(404, "Not found.")
    worker = Worker(org_id=org_id, name=body.name.strip(), job_role=body.job_role,
                    department_id=body.department_id, device_id=body.device_id)
    db.add(worker)
    db.flush()
    log_admin(db, user, org_id, "add_worker", worker.name)
    db.commit()
    return worker_json(db, worker)


def _pick_license(db: Session, org_id: int, department_id: int | None) -> License | None:
    """The license for the worker's department with a free seat, else any live license in the org."""
    licenses = db.scalars(select(License).where(License.org_id == org_id).order_by(License.expiry_date)).all()
    usable = [lic for lic in licenses if license_status(lic) in ("active", "expiring")
              and seats_used(db, lic.id) < lic.seats]
    for lic in usable:
        if department_id and lic.department_id == department_id:
            return lic
    return usable[0] if usable else None


@router.post("/orgs/{org_id}/workers/import")
def import_roster(org_id: int, body: ImportBody, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """Bulk roster importer. CSV columns: name, job_role, department, device_id. Seats are assigned
    from the department's license when it has room, otherwise from any live license."""
    require_org_manager(user, org_id)
    rows = list(csv.DictReader(io.StringIO(body.csv.strip())))
    if len(rows) > MAX_IMPORT_ROWS:
        raise HTTPException(422, f"Import at most {MAX_IMPORT_ROWS} rows at a time.")
    if rows and "name" not in {k.strip().lower() for k in rows[0].keys() if k}:
        raise HTTPException(422, "The CSV needs a header row with a 'name' column.")
    depts = {d.name.lower(): d.id for d in db.scalars(select(Department).where(Department.org_id == org_id))}
    imported, assigned, skipped = 0, 0, []
    for line_no, raw in enumerate(rows, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        if not row.get("name"):
            skipped.append({"line": line_no, "reason": "Missing name"})
            continue
        dept_id = depts.get(row.get("department", "").lower())
        worker = Worker(org_id=org_id, name=row["name"], job_role=row.get("job_role") or None,
                        department_id=dept_id, device_id=row.get("device_id") or None)
        db.add(worker)
        db.flush()
        imported += 1
        lic = _pick_license(db, org_id, dept_id)
        if lic:
            assign_seat(db, lic, worker)
            assigned += 1
        else:
            skipped.append({"line": line_no, "reason": f"{worker.name} was added but no free seat is available"})
    log_admin(db, user, org_id, "import_roster", f"{imported} workers", f"{assigned} seats assigned")
    db.commit()
    return {"imported": imported, "seats_assigned": assigned, "notes": skipped}


def _license_for_change(db: Session, user: User, license_id: int) -> License:
    lic = db.get(License, license_id)
    if not lic:
        raise HTTPException(404, "Not found.")
    require_org_manager(user, lic.org_id)
    return lic


@router.post("/licenses/{license_id}/seats", status_code=201)
def assign(license_id: int, body: AssignBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lic = _license_for_change(db, user, license_id)
    worker = db.get(Worker, body.worker_id)
    if not worker:
        raise HTTPException(404, "Not found.")
    seat = assign_seat(db, lic, worker)
    log_admin(db, user, lic.org_id, "assign_seat", worker.name, lic.contract_key)
    db.commit()
    return {"seat_id": seat.id}


def _seat_for_change(db: Session, user: User, seat_id: int) -> tuple[SeatAssignment, License]:
    seat = db.get(SeatAssignment, seat_id)
    if not seat or seat.revoked_at is not None:
        raise HTTPException(404, "Not found.")
    lic = db.get(License, seat.license_id)
    require_org_manager(user, lic.org_id)
    return seat, lic


def revoke_seat(db: Session, seat: SeatAssignment, reason: str) -> None:
    seat.revoked_at = utcnow()
    seat.revoke_reason = reason


@router.post("/seats/{seat_id}/revoke")
def revoke(seat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    seat, lic = _seat_for_change(db, user, seat_id)
    require_writable_license(lic)
    worker = db.get(Worker, seat.worker_id)
    revoke_seat(db, seat, "revoked")
    log_admin(db, user, lic.org_id, "revoke_seat", worker.name, lic.contract_key)
    db.commit()
    return {"ok": True}


@router.post("/seats/{seat_id}/reclaim")
def reclaim(seat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """One-click reclaim of an idle seat back into the unassigned pool (Screen 4)."""
    seat, lic = _seat_for_change(db, user, seat_id)
    require_writable_license(lic)
    worker = db.get(Worker, seat.worker_id)
    revoke_seat(db, seat, "idle_reclaim")
    log_admin(db, user, lic.org_id, "reclaim_seat", worker.name, lic.contract_key)
    db.commit()
    return {"ok": True, "free_seats": lic.seats - seats_used(db, lic.id)}


@router.post("/seats/{seat_id}/reassign")
def reassign(seat_id: int, body: ReassignBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    seat, lic = _seat_for_change(db, user, seat_id)
    require_writable_license(lic)
    new_worker = db.get(Worker, body.worker_id)
    if not new_worker or new_worker.org_id != lic.org_id:
        raise HTTPException(404, "Not found.")
    if active_assignment_for_worker(db, new_worker.id):
        raise HTTPException(409, f"{new_worker.name} already has a seat.")
    old_worker = db.get(Worker, seat.worker_id)
    revoke_seat(db, seat, "reassigned")
    new_seat = SeatAssignment(license_id=lic.id, worker_id=new_worker.id)
    db.add(new_seat)
    log_admin(db, user, lic.org_id, "reassign_seat", f"{old_worker.name} -> {new_worker.name}", lic.contract_key)
    db.commit()
    return {"seat_id": new_seat.id}


@router.post("/seats/{seat_id}/transfer")
def transfer(seat_id: int, body: TransferBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Move a worker to another department, and optionally move their seat to a license with room."""
    seat, lic = _seat_for_change(db, user, seat_id)
    require_writable_license(lic)
    dept = db.get(Department, body.department_id)
    if not dept or dept.org_id != lic.org_id:
        raise HTTPException(404, "Not found.")
    worker = db.get(Worker, seat.worker_id)
    worker.department_id = dept.id
    detail = f"to {dept.name}"
    if body.license_id and body.license_id != lic.id:
        target = db.get(License, body.license_id)
        if not target or target.org_id != lic.org_id:
            raise HTTPException(404, "Not found.")
        require_writable_license(target)
        if seats_used(db, target.id) >= target.seats:
            raise HTTPException(409, "No free seats on the target license.")
        revoke_seat(db, seat, "transferred")
        db.add(SeatAssignment(license_id=target.id, worker_id=worker.id))
        detail += f", seat moved to {target.contract_key}"
    log_admin(db, user, lic.org_id, "transfer_seat", worker.name, detail)
    db.commit()
    return {"ok": True}
