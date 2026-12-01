import os

# Must be set before the app is imported.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["APP_ENV"] = "development"
os.environ["TAAL_MODE"] = "sample"
os.environ["ALLOW_DEV_HEADER"] = "false"
os.environ["AUTH_MODE"] = "local"  # most tests use the seeded hub accounts; TA'AL sign-in tests switch it
os.environ["ENV_FILE"] = ""  # never read a developer's backend/.env (it may hold live TA'AL credentials)

import pytest
from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, engine
from app.main import app
from app.seed import DEMO_PASSWORD, seed
from app.taal import connector

ADMIN = "admin@taal.example"
DANA = "dana.levi@golan-logistics.example"
COACH = "yoni.coach@golan-logistics.example"
NOA = "noa.admin@negev-services.example"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    connector.clear_cache()
    yield


@pytest.fixture()
def db():
    with SessionLocal() as session:
        yield session


def login_client(email: str, password: str = DEMO_PASSWORD) -> TestClient:
    client = TestClient(app)
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return client


@pytest.fixture()
def admin():
    return login_client(ADMIN)


@pytest.fixture()
def dana():
    return login_client(DANA)


@pytest.fixture()
def coach():
    return login_client(COACH)


@pytest.fixture()
def noa():
    return login_client(NOA)


@pytest.fixture()
def anon():
    return TestClient(app)
