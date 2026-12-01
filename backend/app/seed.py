"""Demo data. Everything here is made up. Run: python -m app.seed [--reset]

The three contracts follow the client's brief (Jerusalem Logistics, Azrieli Retail, Sderot Pilot),
250 seats in total with 218 assigned. Demo logins use the password in DEMO_PASSWORD, so this
refuses to run when APP_ENV=production.
"""
import random
import sys
from datetime import date, timedelta

from sqlalchemy import select

from .config import get_settings
from .db import Base, SessionLocal, engine
from .models import (
    ActivityEvent, AdaEvent, Department, Invoice, License, Organization, PaymentMethod, PurchaseOrder,
    SeatAssignment, SosContact, TaalAccountLink, User, Worker, utcnow,
)
from .security import hash_password
from .services import default_alert_rules, log_admin, run_daily_checks

DEMO_PASSWORD = "DemoPass2026!"
FIRST = ["Noa", "Yael", "Omer", "Dana", "Eli", "Maya", "Tal", "Amir", "Lior", "Shira", "Yonatan", "Rina", "Avi",
         "Hila", "Nadav", "Tamar", "Itai", "Michal", "Ran", "Sivan", "Guy", "Orly", "Ben", "Leah", "Adam", "Dalia"]
LAST = ["Cohen", "Levi", "Mizrahi", "Peretz", "Biton", "Friedman", "Azoulay", "Katz", "Dahan", "Shapiro", "Haddad",
        "Mansour", "Segal", "Goldberg", "Nasser", "Rosen", "Barak", "Avraham", "Hazan", "Klein"]
ROLES = ["Picker", "Packer", "Stock clerk", "Cashier", "Cleaner", "Kitchen helper", "Mail sorter", "Assembler"]


def _fixed_or_relative(fixed: date, fallback_days: int) -> date:
    """Use the date from the client's brief while it is still in the future, otherwise a relative date."""
    return fixed if fixed > date.today() else date.today() + timedelta(days=fallback_days)


def seed(db) -> None:
    rnd = random.Random(2026)
    now = utcnow()
    today = date.today()

    # Platform staff and two customers
    admin = User(email="admin@taal.example", name="TA'AL Admin", role="platform_admin",
                 password_hash=hash_password(DEMO_PASSWORD))
    db.add(admin)
    golan = Organization(name="Golan Logistics", country="IL", tax_id="123456789", billing_contact_name="Dana Levi",
                         billing_contact_email="finance@golan-logistics.example")
    negev = Organization(name="Negev Community Services", country="IL")
    db.add_all([golan, negev])
    db.flush()
    for org in (golan, negev):
        default_alert_rules(db, org.id)

    db.add_all([
        User(org_id=golan.id, email="dana.levi@golan-logistics.example", name="Dana Levi", role="org_admin",
             password_hash=hash_password(DEMO_PASSWORD)),
        User(org_id=golan.id, email="yoni.coach@golan-logistics.example", name="Yoni Barak", role="job_coach",
             password_hash=hash_password(DEMO_PASSWORD)),
        User(org_id=negev.id, email="noa.admin@negev-services.example", name="Noa Peretz", role="org_admin",
             password_hash=hash_password(DEMO_PASSWORD)),
    ])

    # Departments (hierarchy)
    hq = Department(org_id=golan.id, name="Golan Logistics")
    db.add(hq)
    db.flush()
    jer = Department(org_id=golan.id, parent_id=hq.id, name="Jerusalem Logistics Center")
    sde = Department(org_id=golan.id, parent_id=hq.id, name="Sderot Pilot Hub")
    azr = Department(org_id=golan.id, parent_id=hq.id, name="Azrieli Retail - Malha Branch")
    db.add_all([jer, sde, azr])
    db.flush()

    # Contracts from the brief
    contracts = [
        ("TLV-ENT-001", "enterprise", 100, jer, _fixed_or_relative(date(2027, 4, 15), 137), 92),
        ("TLV-SME-002", "sme", 50, azr, _fixed_or_relative(date(2026, 11, 30), 21), 46),
        ("TLV-MUN-003", "municipal", 100, sde, _fixed_or_relative(date(2026, 12, 10), 40), 80),
    ]
    setup = {"enterprise": 30000.0, "sme": 1500.0, "municipal": 10000.0}
    licenses = []
    for key, tier, seats, dept, expiry, _ in contracts:
        lic = License(org_id=golan.id, department_id=dept.id, contract_key=key, tier=tier, seats=seats,
                      start_date=expiry - timedelta(days=365), expiry_date=expiry, term_years=1,
                      price_per_seat_month=10.0, setup_fee=setup[tier], addons=[])
        db.add(lic)
        licenses.append(lic)
    negev_lic = License(org_id=negev.id, contract_key="TLV-FRN-004", tier="franchise", seats=5,
                        start_date=today - timedelta(days=165), expiry_date=today + timedelta(days=200),
                        term_years=1, price_per_seat_month=10.0, setup_fee=1000.0, addons=[])
    db.add(negev_lic)
    db.flush()

    # Workers and seat assignments: 218 of 250 seats in use
    workers = []
    for lic, (_, _, _, dept, _, count) in zip(licenses, contracts):
        for _ in range(count):
            w = Worker(org_id=golan.id, department_id=dept.id, name=f"{rnd.choice(FIRST)} {rnd.choice(LAST)}",
                       job_role=rnd.choice(ROLES), device_id=f"dev-{rnd.randrange(10**6):06d}")
            roll = rnd.random()
            if roll < 0.06:  # idle for more than 14 days
                w.last_active_at = now - timedelta(days=rnd.randint(15, 40))
            elif roll < 0.08:
                w.last_active_at = None
            else:
                w.last_active_at = now - timedelta(hours=rnd.randint(1, 70))
            db.add(w)
            db.flush()
            db.add(SeatAssignment(license_id=lic.id, worker_id=w.id, assigned_at=now - timedelta(days=60)))
            workers.append(w)
    for i in range(5):
        w = Worker(org_id=negev.id, name=f"{rnd.choice(FIRST)} {rnd.choice(LAST)}", job_role=rnd.choice(ROLES),
                   device_id=f"dev-n{i}", last_active_at=now - timedelta(hours=rnd.randint(1, 30)))
        db.add(w)
        db.flush()
        db.add(SeatAssignment(license_id=negev_lic.id, worker_id=w.id, assigned_at=now - timedelta(days=60)))
    # Unassigned workers who are waiting for a seat
    for _ in range(4):
        db.add(Worker(org_id=golan.id, department_id=azr.id, name=f"{rnd.choice(FIRST)} {rnd.choice(LAST)}",
                      job_role=rnd.choice(ROLES)))

    # Activity in the last 24 hours (utilization timeline)
    for w in rnd.sample([w for w in workers if w.last_active_at and w.last_active_at > now - timedelta(hours=70)], 90):
        at = now - timedelta(minutes=rnd.randint(5, 23 * 60))
        db.add(ActivityEvent(org_id=golan.id, worker_id=w.id, kind="login", at=at))
        for _ in range(rnd.randint(1, 4)):
            db.add(ActivityEvent(org_id=golan.id, worker_id=w.id, kind="step_completed",
                                 at=at + timedelta(minutes=rnd.randint(5, 120))))

    # Sample assistance events for the audit log (clearly marked as sample data)
    kinds = [("step_guidance", "Step-by-step guidance shown"), ("ai_pacing", "Pacing adjusted for the worker"),
             ("whatsapp_sos", "SOS button pressed; on-call job coach contacted")]
    for _ in range(30):
        kind, detail = rnd.choices(kinds, weights=[6, 3, 1])[0]
        db.add(AdaEvent(org_id=golan.id, worker_id=rnd.choice(workers).id, kind=kind, detail=detail, sample=True,
                        at=now - timedelta(hours=rnd.randint(1, 24 * 20))))

    # Billing: invoices, one approved PO, one saved card (last four digits only)
    for i, lic in enumerate(licenses, start=1):
        subtotal = lic.seats * 120.0 + lic.setup_fee
        vat = round(subtotal * 0.18, 2)
        inv = Invoice(org_id=golan.id, license_id=lic.id, number=f"INV-SEED-{i:05d}", kind="purchase",
                      subtotal=subtotal, vat=vat, total=round(subtotal + vat, 2), status="issued",
                      issued_at=now - timedelta(days=365 - i * 3),
                      lines=[{"description": f"{lic.seats} seats x $10/month x 12 months", "amount": lic.seats * 120.0},
                             {"description": "One-time setup", "amount": lic.setup_fee}])
        db.add(inv)
        db.flush()
        if lic.contract_key == "TLV-MUN-003":
            db.add(PurchaseOrder(org_id=golan.id, license_id=lic.id, invoice_id=inv.id, po_number="PO-SDEROT-2026",
                                 budget_code="MUN-4410", amount=inv.total, status="approved", decided_by=admin.email))
    db.add(PaymentMethod(org_id=golan.id, kind="card", label="Corporate card", last4="4242", is_default=True))
    db.add(SosContact(org_id=golan.id, name="Yoni Barak (on call)", email="yoni.coach@golan-logistics.example",
                      phone="+972-50-000-0000"))

    # TA'AL accounts each customer may see on the mobile dashboard
    for acc in ("acc-1001", "acc-1002", "acc-1003"):
        db.add(TaalAccountLink(org_id=golan.id, taal_account_id=acc))
    db.add(TaalAccountLink(org_id=negev.id, taal_account_id="acc-2001"))
    log_admin(db, admin, golan.id, "seed", "demo data")
    db.commit()
    run_daily_checks(db)


def main() -> None:
    if get_settings().is_production:
        sys.exit("Refusing to load demo data in production.")
    if "--reset" in sys.argv:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(Organization.id)):
            sys.exit("Database already has data. Use --reset to start over.")
        seed(db)
    print("Demo data loaded.")
    print("Platform admin: admin@taal.example")
    print("Org admin:      dana.levi@golan-logistics.example")
    print(f"Password for all demo users: {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
