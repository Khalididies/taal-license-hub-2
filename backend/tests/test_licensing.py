from datetime import date, timedelta

from sqlalchemy import select

from app import pricing
from app.models import AdminAction, License, SeatAssignment, Worker

ENT, SME, MUN = 1, 2, 3  # license ids from the seed


def licenses_by_key(client, org=1):
    rows = client.get(f"/api/orgs/{org}/portfolio").json()["licenses"]
    return {r["contract_key"]: r for r in rows}


# ---- Screen 1 ----

def test_portfolio_matches_the_brief(dana):
    data = dana.get("/api/orgs/1/portfolio").json()
    kpis = data["kpis"]
    assert kpis["total_seats"] == 250
    assert kpis["assigned_seats"] == 218
    assert kpis["buffer_seats"] == 32
    assert {r["contract_key"] for r in data["licenses"]} == {"TLV-ENT-001", "TLV-SME-002", "TLV-MUN-003"}
    assert kpis["annual_recurring_investment"] == 250 * 120.0


def test_org_switcher_lists_only_allowed_orgs(admin, dana):
    assert len(admin.get("/api/orgs").json()) == 2
    assert [o["id"] for o in dana.get("/api/orgs").json()] == [1]


def test_customer_cannot_read_another_orgs_data(noa):
    for path in ("portfolio", "workers", "utilization", "invoices", "billing", "ada-events", "alert-rules", "admin-log"):
        assert noa.get(f"/api/orgs/1/{path}").status_code == 404, path


# ---- Screen 2: pricing ----

def test_tier_prices_match_the_brief():
    expected = [(1, "franchise", 1000), (5, "franchise", 1000), (6, "sme", 1500), (15, "sme", 1500),
                (16, "municipal", 10000), (50, "municipal", 10000), (51, "enterprise", 30000), (250, "enterprise", 30000),
                (300, "enterprise", 30000)]
    for seats, tier, setup in expected:
        q = pricing.quote(seats)
        assert q["tier"] == tier and q["setup_fee"] == setup, seats
        assert q["price_per_seat_month"] == 10


def test_quote_year_one_vs_recurring():
    q = pricing.quote(10)
    assert q["year1_investment"] == 10 * 120 + 1500
    assert q["recurring_year2_plus"] == 1200


def test_term_discounts():
    assert pricing.quote(10, 2)["saas_term_total"] == round(10 * 120 * 2 * 0.95, 2)
    assert pricing.quote(10, 3)["saas_term_total"] == round(10 * 120 * 3 * 0.90, 2)


def test_quote_endpoint_adds_israeli_vat(dana):
    q = dana.get("/api/orgs/1/quote", params={"seats": 10}).json()
    assert q["vat_rate"] == 0.18
    assert q["total_due"] == round(q["subtotal"] * 1.18, 2)


def test_addons_are_listed_but_not_charged(dana):
    q = dana.get("/api/orgs/1/quote", params={"seats": 10, "addons": "whatsapp_sos"}).json()
    assert q["addons"][0]["price_set"] is False and q["addons_note"]
    assert q["subtotal"] == 10 * 120 + 1500


def test_bad_quotes_are_rejected(dana):
    assert dana.get("/api/orgs/1/quote", params={"seats": 0}).status_code == 422
    assert dana.get("/api/orgs/1/quote", params={"seats": 5, "term_years": 4}).status_code == 422
    assert dana.get("/api/orgs/1/quote", params={"seats": 5, "addons": "nope"}).status_code == 422


def test_purchase_by_invoice_creates_active_license_and_invoice(dana):
    resp = dana.post("/api/orgs/1/purchases", json={"seats": 12, "term_years": 2})
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "active" and body["contract_key"].startswith("TLV-SME-")
    invoices = dana.get("/api/orgs/1/invoices").json()
    assert invoices[0]["number"] == body["invoice_number"] and invoices[0]["status"] == "issued"
    pdf = dana.get(f"/api/invoices/{invoices[0]['id']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and pdf.content.rstrip().endswith(b"%%EOF")


def test_purchase_by_po_waits_for_approval(dana, admin):
    resp = dana.post("/api/orgs/1/purchases", json={"seats": 20, "payment": "po", "po_number": "PO-77"})
    body = resp.json()
    assert body["status"] == "pending_po"
    lic_id = body["license_id"]
    worker = dana.post("/api/orgs/1/workers", json={"name": "Test Worker"}).json()
    assert dana.post(f"/api/licenses/{lic_id}/seats", json={"worker_id": worker["id"]}).status_code == 409
    pending = admin.get("/api/purchase-orders/pending").json()
    po = next(p for p in pending if p["po_number"] == "PO-77")
    assert dana.post(f"/api/purchase-orders/{po['id']}/approve").status_code == 403  # customers cannot approve
    assert admin.post(f"/api/purchase-orders/{po['id']}/approve").status_code == 200
    assert dana.post(f"/api/licenses/{lic_id}/seats", json={"worker_id": worker["id"]}).status_code == 201


def test_purchase_by_po_needs_a_number(dana):
    assert dana.post("/api/orgs/1/purchases", json={"seats": 20, "payment": "po"}).status_code == 422


def test_rejected_po_never_activates(dana, admin):
    lic_id = dana.post("/api/orgs/1/purchases", json={"seats": 6, "payment": "po", "po_number": "PO-88"}).json()["license_id"]
    po = next(p for p in admin.get("/api/purchase-orders/pending").json() if p["po_number"] == "PO-88")
    assert admin.post(f"/api/purchase-orders/{po['id']}/reject").status_code == 200
    status = next(r for r in dana.get("/api/orgs/1/portfolio").json()["licenses"] if r["id"] == lic_id)["status"]
    assert status == "expired"
    assert admin.post(f"/api/purchase-orders/{po['id']}/approve").status_code == 409


def test_job_coach_cannot_buy(coach):
    assert coach.post("/api/orgs/1/purchases", json={"seats": 5}).status_code == 403


# ---- Screen 3: seats ----

def test_assign_seat_is_capped_by_the_pool(dana):
    # SME license has 50 seats and 46 used; 4 unassigned workers exist in the Azrieli department
    free = [w for w in dana.get("/api/orgs/1/workers").json() if w["seat_id"] is None]
    assert len(free) == 4
    for w in free:
        assert dana.post(f"/api/licenses/{SME}/seats", json={"worker_id": w["id"]}).status_code == 201
    extra = dana.post("/api/orgs/1/workers", json={"name": "One Too Many"}).json()
    resp = dana.post(f"/api/licenses/{SME}/seats", json={"worker_id": extra["id"]})
    assert resp.status_code == 409 and "No free seats" in resp.json()["detail"]


def test_worker_cannot_hold_two_seats(dana):
    holder = next(w for w in dana.get("/api/orgs/1/workers").json() if w["seat_id"])
    assert dana.post(f"/api/licenses/{MUN}/seats", json={"worker_id": holder["id"]}).status_code == 409


def test_revoke_frees_a_seat(dana):
    before = dana.get("/api/orgs/1/portfolio").json()["kpis"]["buffer_seats"]
    seat = next(w for w in dana.get("/api/orgs/1/workers").json() if w["seat_id"])["seat_id"]
    assert dana.post(f"/api/seats/{seat}/revoke").status_code == 200
    assert dana.get("/api/orgs/1/portfolio").json()["kpis"]["buffer_seats"] == before + 1
    assert dana.post(f"/api/seats/{seat}/revoke").status_code == 404  # already revoked


def test_reassign_moves_seat_to_another_worker(dana):
    workers = dana.get("/api/orgs/1/workers").json()
    holder = next(w for w in workers if w["seat_id"] and w["license_id"] == ENT)
    free = next(w for w in workers if w["seat_id"] is None)
    assert dana.post(f"/api/seats/{holder['seat_id']}/reassign", json={"worker_id": free["id"]}).status_code == 200
    after = {w["id"]: w for w in dana.get("/api/orgs/1/workers").json()}
    assert after[holder["id"]]["seat_id"] is None and after[free["id"]]["license_id"] == ENT


def test_transfer_changes_department_and_license(dana):
    workers = dana.get("/api/orgs/1/workers").json()
    holder = next(w for w in workers if w["seat_id"] and w["license_id"] == ENT)  # ENT has 8 free seats
    dept = next(d for d in dana.get("/api/orgs/1/departments").json()[0]["children"] if d["name"] == "Sderot Pilot Hub")
    resp = dana.post(f"/api/seats/{holder['seat_id']}/transfer", json={"department_id": dept["id"], "license_id": MUN})
    assert resp.status_code == 200
    moved = next(w for w in dana.get("/api/orgs/1/workers").json() if w["id"] == holder["id"])
    assert moved["license_id"] == MUN and moved["department_id"] == dept["id"]


def test_department_tree_has_seat_counts(dana):
    root = dana.get("/api/orgs/1/departments").json()[0]
    assert root["name"] == "Golan Logistics" and len(root["children"]) == 3
    assert sum(c["seats"] for c in root["children"]) == 250


def test_csv_import_assigns_seats_and_reports_skips(dana):
    csv_text = ("name,job_role,department,device_id\n"
                "Ayelet Gold,Picker,Jerusalem Logistics Center,dev-a1\n"
                "Boaz Stone,Packer,Jerusalem Logistics Center,dev-a2\n"
                ",Packer,Jerusalem Logistics Center,dev-a3\n")
    result = dana.post("/api/orgs/1/workers/import", json={"csv": csv_text}).json()
    assert result["imported"] == 2 and result["seats_assigned"] == 2
    assert any("Missing name" in n["reason"] for n in result["notes"])


def test_csv_import_needs_a_name_column(dana):
    assert dana.post("/api/orgs/1/workers/import", json={"csv": "job_role\nPicker"}).status_code == 422


def test_csv_import_without_free_seats_still_adds_workers(noa):
    result = noa.post("/api/orgs/2/workers/import", json={"csv": "name\nSomeone New"}).json()
    assert result["imported"] == 1 and result["seats_assigned"] == 0 and result["notes"]


# ---- Screen 4: utilization ----

def test_utilization_counts_idle_seats(dana):
    u = dana.get("/api/orgs/1/utilization").json()
    assert u["total_seats"] == 250 and u["assigned_seats"] == 218
    assert u["active_seats"] + u["idle_seats"] == 218 and u["idle_seats"] > 0
    assert u["utilization_pct"] == round(u["active_seats"] * 100 / 250)
    assert len(u["timeline"]) == 24 and len(u["idle_seats_list"]) == u["idle_seats"]
    assert all(r["days_idle"] > 14 for r in u["idle_seats_list"])


def test_reclaim_idle_seat_returns_it_to_the_pool(dana):
    u = dana.get("/api/orgs/1/utilization").json()
    seat = u["idle_seats_list"][0]["seat_id"]
    assert dana.post(f"/api/seats/{seat}/reclaim").status_code == 200
    after = dana.get("/api/orgs/1/utilization").json()
    assert after["idle_seats"] == u["idle_seats"] - 1 and after["assigned_seats"] == 217


# ---- Screen 6: renewal ----

def test_renewal_quote_and_renew_extend_the_term(dana):
    before = licenses_by_key(dana)["TLV-MUN-003"]
    q = dana.get(f"/api/licenses/{MUN}/renewal-quote", params={"term_years": 3, "seats": 120}).json()
    assert q["term_discount_pct"] == 10 and q["setup_fee"] == 0 and q["current_seats"] == 100
    resp = dana.post(f"/api/licenses/{MUN}/renew", json={"term_years": 3, "seats": 120, "signature_name": "Dana Levi"})
    assert resp.status_code == 200
    after = licenses_by_key(dana)["TLV-MUN-003"]
    assert after["seats"] == 120
    old = date.fromisoformat(before["expiry_date"])
    assert after["expiry_date"] == pricing.add_years(old, 3).isoformat()  # added on top of the current term


def test_renewal_needs_a_signature(dana):
    assert dana.post(f"/api/licenses/{MUN}/renew", json={"term_years": 1, "signature_name": "  "}).status_code == 422


def test_renewal_cannot_drop_below_seats_in_use(dana):
    assert dana.get(f"/api/licenses/{MUN}/renewal-quote", params={"seats": 50}).status_code == 422
    assert dana.post(f"/api/licenses/{MUN}/renew", json={"seats": 50, "signature_name": "D"}).status_code == 422


def test_renewal_with_po_creates_pending_po(dana, admin):
    dana.post(f"/api/licenses/{ENT}/renew", json={"term_years": 1, "signature_name": "Dana", "po_number": "PO-REN-1"})
    assert any(p["po_number"] == "PO-REN-1" for p in admin.get("/api/purchase-orders/pending").json())


def test_expired_license_is_read_only_until_renewed(dana, db):
    lic = db.get(License, SME)
    lic.expiry_date = date.today() - timedelta(days=1)
    db.commit()
    workers = dana.get("/api/orgs/1/workers").json()
    free = next(w for w in workers if w["seat_id"] is None)
    holder = next(w for w in workers if w["license_id"] == SME)
    assert dana.post(f"/api/licenses/{SME}/seats", json={"worker_id": free["id"]}).status_code == 409
    assert dana.post(f"/api/seats/{holder['seat_id']}/revoke").status_code == 409
    assert dana.get("/api/orgs/1/portfolio").status_code == 200  # reading still works
    assert dana.post(f"/api/licenses/{SME}/renew", json={"term_years": 1, "signature_name": "Dana"}).status_code == 200
    assert dana.post(f"/api/licenses/{SME}/seats", json={"worker_id": free["id"]}).status_code == 201


# ---- Admin activity log ----

def test_every_change_endpoint_writes_one_admin_log_entry(dana, db):
    def count():
        return len(db.scalars(select(AdminAction).where(AdminAction.org_id == 1)).all())

    workers = dana.get("/api/orgs/1/workers").json()
    holder = next(w for w in workers if w["seat_id"])
    free = next(w for w in workers if w["seat_id"] is None)
    dept_id = dana.get("/api/orgs/1/departments").json()[0]["id"]
    method_id = dana.get("/api/orgs/1/billing").json()["payment_methods"][0]["id"]
    rule_id = dana.get("/api/orgs/1/alert-rules").json()["rules"][0]["id"]
    user_id = next(u["id"] for u in dana.get("/api/orgs/1/users").json() if u["role"] == "job_coach")
    steps = [
        lambda: dana.post("/api/orgs/1/users", json={"email": "log1@golan-logistics.example", "name": "L"}),
        lambda: dana.patch(f"/api/users/{user_id}", json={"name": "Renamed Coach"}),
        lambda: dana.post("/api/orgs/1/departments", json={"name": "New Dept"}),
        lambda: dana.post("/api/orgs/1/workers", json={"name": "Logged Worker"}),
        lambda: dana.post(f"/api/licenses/{ENT}/seats", json={"worker_id": free["id"]}),
        lambda: dana.post(f"/api/seats/{holder['seat_id']}/revoke"),
        lambda: dana.post("/api/orgs/1/purchases", json={"seats": 5}),
        lambda: dana.post(f"/api/licenses/{MUN}/renew", json={"signature_name": "Dana"}),
        lambda: dana.patch("/api/orgs/1/billing", json={"tax_id": "999"}),
        lambda: dana.post("/api/orgs/1/payment-methods", json={"kind": "card", "label": "Spare", "last4": "1111"}),
        lambda: dana.delete(f"/api/orgs/1/payment-methods/{method_id}"),
        lambda: dana.put("/api/orgs/1/alert-rules", json={"rules": [{"id": rule_id, "threshold": 85}]}),
    ]
    for step in steps:
        before = count()
        resp = step()
        assert resp.status_code in (200, 201), resp.text
        assert count() == before + 1


def test_admin_log_is_visible_to_admins_only(dana, coach, admin):
    dana.post("/api/orgs/1/departments", json={"name": "Visible"})
    assert any(a["action"] == "add_department" for a in dana.get("/api/orgs/1/admin-log").json())
    assert admin.get("/api/orgs/1/admin-log").status_code == 200
    assert coach.get("/api/orgs/1/admin-log").status_code == 403


def test_job_coach_can_read_but_not_change(coach):
    assert coach.get("/api/orgs/1/portfolio").status_code == 200
    seat = next(w for w in coach.get("/api/orgs/1/workers").json() if w["seat_id"])["seat_id"]
    assert coach.post(f"/api/seats/{seat}/revoke").status_code == 403
    assert coach.post("/api/orgs/1/workers", json={"name": "Nope"}).status_code == 403
