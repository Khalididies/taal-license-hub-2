"""Signing in with TA'AL editor accounts (AUTH_MODE=taal). TA'AL's POST /editor/login is faked."""
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import TaalAccountLink, User
from app.taal import connector

EDITORS = {
    # name: (password, user object TA'AL returns)
    "boss": ("pw-boss", {"id": "ed-admin", "name": "TA'AL Boss", "email": "boss@taal.example", "role": "ADMIN",
                         "phone": "050-PRIVATE", "sites": []}),
    "golan": ("pw-golan", {"id": "ed-golan", "name": "Golan Editor", "email": "editor@golan.example", "role": "EDITOR",
                           "sites": [{"id": "site-golan", "name": "Golan site"}]}),
    "loner": ("pw-loner", {"id": "ed-loner", "name": "Unlinked", "email": "", "role": "EDITOR",
                           "sites": [{"id": "site-nobody"}]}),
}


@pytest.fixture()
def taal_auth(monkeypatch, db):
    monkeypatch.setenv("AUTH_MODE", "taal")
    monkeypatch.setenv("TAAL_API_BASE_URL", "https://taal.example/api")
    connector.clear_cache()
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None, **kw):
        calls.append((url, json))
        found = EDITORS.get(json["name"])
        if not found or found[0] != json["password"]:
            return httpx.Response(403, json={"statusCode": 403, "message": "Invalid username or password"})
        return httpx.Response(201, json={"token": "EDITOR-TOKEN-SECRET", "user": found[1]})

    monkeypatch.setattr(httpx, "post", fake_post)
    db.add(TaalAccountLink(org_id=1, taal_account_id="site-golan"))  # org 1 = Golan Logistics in the seed
    db.commit()
    return calls


def _login(name, password):
    c = TestClient(app)
    return c, c.post("/api/auth/login", json={"username": name, "password": password})


def test_admin_editor_becomes_platform_admin_and_token_stays_on_server(taal_auth):
    c, r = _login("boss", "pw-boss")
    assert r.status_code == 200, r.text
    assert taal_auth[0] == ("https://taal.example/editor/login", {"name": "boss", "password": "pw-boss"})
    assert r.json()["user"]["role"] == "platform_admin" and r.json()["user"]["org_id"] is None
    assert "EDITOR-TOKEN-SECRET" not in r.text and "EDITOR-TOKEN-SECRET" not in str(r.cookies)
    assert "050-PRIVATE" not in r.text
    me = c.get("/api/auth/me").json()
    assert me["email"] == "boss@taal.example" and me["name"] == "TA'AL Boss"
    assert len(c.get("/api/orgs").json()) >= 2  # staff see every customer


def test_editor_joins_the_org_linked_to_their_site(taal_auth):
    c, r = _login("golan", "pw-golan")
    assert r.status_code == 200, r.text
    u = r.json()["user"]
    assert u["role"] == "org_admin" and u["org_id"] == 1
    assert [o["id"] for o in c.get("/api/orgs").json()] == [1]
    assert c.get("/api/orgs/1/portfolio").status_code == 200
    assert c.get("/api/orgs/2/portfolio").status_code == 404  # another customer stays invisible


def test_signing_in_again_reuses_the_same_user(taal_auth, db):
    _login("golan", "pw-golan")
    _login("golan", "pw-golan")
    assert len(db.scalars(select(User).where(User.taal_editor_id == "ed-golan")).all()) == 1


def test_editor_without_a_hub_org_sees_only_their_own_taal_sites(taal_auth):
    c, r = _login("loner", "pw-loner")  # TA'AL assigns them site-nobody; no hub organization
    assert r.status_code == 200, r.text
    assert r.json()["user"]["org_id"] is None
    assert c.get("/api/orgs").json() == []
    c2, _ = _login("golan", "pw-golan")
    assert "site-nobody" not in {a["id"] for a in c2.get("/api/taal/accounts").json()["accounts"]}


def test_editor_added_on_users_page_by_email_gets_that_org_and_role(dana, taal_auth):  # dana signs in first (local)
    EDITORS["coachy"] = ("pw-c", {"id": "ed-coach", "name": "Coach", "email": "coach@golan.example", "role": "EDITOR",
                                  "sites": []})
    try:
        r = dana.post("/api/orgs/1/users", json={"email": "coach@golan.example", "name": "Coach", "role": "job_coach"})
        assert r.status_code == 201 and r.json()["invite_pending"] is True
        _, r = _login("coachy", "pw-c")
        assert r.status_code == 200, r.text
        assert r.json()["user"]["org_id"] == 1 and r.json()["user"]["role"] == "job_coach"
    finally:
        EDITORS.pop("coachy")


def test_wrong_password_is_refused_without_detail(taal_auth):
    _, r = _login("golan", "nope")
    assert r.status_code == 401 and "incorrect" in r.json()["detail"]


def test_sixth_failed_taal_login_is_locked_out(taal_auth):
    for _ in range(5):
        assert _login("golan", "nope")[1].status_code == 401
    n = len(taal_auth)
    assert _login("golan", "pw-golan")[1].status_code == 429
    assert len(taal_auth) == n  # locked out before asking TA'AL


def test_taal_down_gives_503_not_a_leak(taal_auth, monkeypatch):
    def boom(url, **kw):
        raise httpx.ConnectError("cannot reach " + url)
    monkeypatch.setattr(httpx, "post", boom)
    _, r = _login("golan", "pw-golan")
    assert r.status_code == 503 and "taal.example" not in r.text


def test_hub_passwords_do_not_work_in_taal_mode(taal_auth):
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": "dana.levi@golan-logistics.example", "password": "DemoPass2026!"})
    assert r.status_code == 401
    assert c.post("/api/auth/forgot-password", json={"email": "x@y.z"}).status_code == 400


def test_deactivated_user_cannot_sign_in(taal_auth, db):
    _login("golan", "pw-golan")
    u = db.scalar(select(User).where(User.taal_editor_id == "ed-golan"))
    u.active = False
    db.commit()
    _, r = _login("golan", "pw-golan")
    assert r.status_code == 403


def test_auth_config_is_public(anon, monkeypatch):
    assert anon.get("/api/auth/config").json() == {"mode": "local"}
    monkeypatch.setenv("AUTH_MODE", "taal")
    assert anon.get("/api/auth/config").json() == {"mode": "taal"}


def test_production_refuses_local_sign_in_and_missing_taal(monkeypatch):
    from app.config import check_production_settings
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET", "x" * 40)
    monkeypatch.setenv("INTEGRATION_API_KEY", "real-key")
    monkeypatch.setenv("AUTH_MODE", "local")
    with pytest.raises(RuntimeError, match="AUTH_MODE"):
        check_production_settings()
    monkeypatch.setenv("AUTH_MODE", "taal")
    monkeypatch.setenv("TAAL_API_BASE_URL", "")
    with pytest.raises(RuntimeError, match="not configured"):
        check_production_settings()
