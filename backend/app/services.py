"""Shared business rules used by the routers."""
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import (
    ActivityEvent, AdaEvent, AdminAction, AlertRule, License, Notification, Organization,
    SeatAssignment, User, Worker, utcnow,
)

IDLE_DAYS_DEFAULT = 14


def log_admin(db: Session, user: User, org_id: int | None, action: str, target: str = "", details: str = "") -> None:
    """One helper called from every change endpoint (the admin activity log)."""
    db.add(AdminAction(org_id=org_id, user_email=user.email, action=action, target=target, details=details))


def log_ada(db: Session, org_id: int, kind: str, worker_id: int | None = None, detail: str = "",
            sample: bool = False, at: datetime | None = None) -> None:
    db.add(AdaEvent(org_id=org_id, worker_id=worker_id, kind=kind, detail=detail, sample=sample, at=at or utcnow()))


def get_org_or_404(db: Session, org_id: int) -> Organization:
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Not found.")
    return org


def license_status(lic: License, today: date | None = None) -> str:
    today = today or date.today()
    if lic.pending_po:
        return "pending_po"
    if lic.expiry_date < today:
        return "expired"
    if (lic.expiry_date - today).days <= get_settings().expiring_days:
        return "expiring"
    return "active"


def seats_used(db: Session, license_id: int) -> int:
    return db.scalar(
        select(func.count()).select_from(SeatAssignment)
        .where(SeatAssignment.license_id == license_id, SeatAssignment.revoked_at.is_(None))
    ) or 0


def require_writable_license(lic: License) -> None:
    """An expired license is read-only (the client's answer). Pending POs cannot assign seats yet."""
    status = license_status(lic)
    if status == "expired":
        raise HTTPException(409, "This license has expired and is read-only. Renew it to change seats.")
    if status == "pending_po":
        raise HTTPException(409, "This license is waiting for purchase order approval.")


def active_assignment_for_worker(db: Session, worker_id: int) -> SeatAssignment | None:
    return db.scalar(select(SeatAssignment).where(
        SeatAssignment.worker_id == worker_id, SeatAssignment.revoked_at.is_(None)))


def assign_seat(db: Session, lic: License, worker: Worker) -> SeatAssignment:
    if worker.org_id != lic.org_id:
        raise HTTPException(404, "Not found.")
    require_writable_license(lic)
    if active_assignment_for_worker(db, worker.id):
        raise HTTPException(409, f"{worker.name} already has a seat.")
    if seats_used(db, lic.id) >= lic.seats:
        raise HTTPException(409, "No free seats on this license.")
    seat = SeatAssignment(license_id=lic.id, worker_id=worker.id)
    db.add(seat)
    db.flush()
    return seat


def idle_cutoff(days: int = IDLE_DAYS_DEFAULT) -> datetime:
    return utcnow() - timedelta(days=days)


def is_idle(worker: Worker, assigned_at: datetime, days: int = IDLE_DAYS_DEFAULT) -> bool:
    """Idle means no activity for more than `days`. A worker never seen counts from the day the seat was given."""
    last = worker.last_active_at or assigned_at
    return last < idle_cutoff(days)


def idle_threshold(db: Session, org_id: int) -> int:
    rule = db.scalar(select(AlertRule).where(AlertRule.org_id == org_id, AlertRule.kind == "idle"))
    return rule.threshold if rule else IDLE_DAYS_DEFAULT


def default_alert_rules(db: Session, org_id: int) -> None:
    """Capacity at 90%, idle after 14 days, expiry reminders at 60, 30 and 7 days (Screen 8)."""
    for kind, threshold in (("capacity", 90), ("idle", 14), ("expiry", 60), ("expiry", 30), ("expiry", 7)):
        db.add(AlertRule(org_id=org_id, kind=kind, threshold=threshold))


def run_daily_checks(db: Session, today: date | None = None) -> int:
    """Create notifications for capacity, idle seats and upcoming expiry. Returns how many were created.

    Notifications are recorded in the portal only. Real email, SMS and WhatsApp sending is not built yet.
    """
    today = today or date.today()
    created = 0

    def notify(org_id: int, kind: str, key: str, message: str, rule: AlertRule) -> None:
        nonlocal created
        if db.scalar(select(Notification.id).where(Notification.org_id == org_id, Notification.dedupe_key == key)):
            return
        channels = [c for c in ("email", "in_app", "sms", "whatsapp") if getattr(rule, c)]
        db.add(Notification(org_id=org_id, kind=kind, message=message, channels=channels, dedupe_key=key))
        created += 1

    for org in db.scalars(select(Organization)):
        rules = db.scalars(select(AlertRule).where(AlertRule.org_id == org.id, AlertRule.enabled.is_(True))).all()
        licenses = db.scalars(select(License).where(License.org_id == org.id, License.pending_po.is_(False))).all()
        live = [lic for lic in licenses if lic.expiry_date >= today]
        total_seats = sum(lic.seats for lic in live)
        used = sum(seats_used(db, lic.id) for lic in live)

        for rule in rules:
            if rule.kind == "capacity" and total_seats and used * 100 >= rule.threshold * total_seats:
                notify(org.id, "capacity", f"capacity:{rule.threshold}:{today:%Y-%m}",
                       f"{used} of {total_seats} seats are assigned ({round(used * 100 / total_seats)}%).", rule)
            elif rule.kind == "idle":
                rows = db.execute(
                    select(Worker, SeatAssignment).join(SeatAssignment, SeatAssignment.worker_id == Worker.id)
                    .where(Worker.org_id == org.id, SeatAssignment.revoked_at.is_(None))
                ).all()
                idle = [w for w, s in rows if is_idle(w, s.assigned_at, rule.threshold)]
                if idle:
                    notify(org.id, "idle", f"idle:{rule.threshold}:{today.isoformat()}",
                           f"{len(idle)} seats have had no activity for more than {rule.threshold} days.", rule)
            elif rule.kind == "expiry":
                for lic in live:
                    days_left = (lic.expiry_date - today).days
                    if days_left <= rule.threshold:
                        notify(org.id, "expiry", f"expiry:{lic.id}:{rule.threshold}",
                               f"License {lic.contract_key} expires in {days_left} days ({lic.expiry_date}).", rule)
    db.commit()
    return created


def worker_json(db: Session, worker: Worker, seat: SeatAssignment | None = None, lic: License | None = None) -> dict:
    return {
        "id": worker.id,
        "name": worker.name,
        "job_role": worker.job_role,
        "department_id": worker.department_id,
        "device_id": worker.device_id,
        "last_active_at": worker.last_active_at.isoformat() if worker.last_active_at else None,
        "seat_id": seat.id if seat else None,
        "license_id": seat.license_id if seat else None,
        "contract_key": lic.contract_key if lic else None,
        "idle": bool(seat and is_idle(worker, seat.assigned_at)),
    }


def record_activity(db: Session, worker: Worker, kind: str = "login", at: datetime | None = None) -> None:
    at = at or utcnow()
    db.add(ActivityEvent(org_id=worker.org_id, worker_id=worker.id, kind=kind, at=at))
    if not worker.last_active_at or at > worker.last_active_at:
        worker.last_active_at = at
