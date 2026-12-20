import os

os.environ.update({
    "DATABASE_URL": "sqlite://",
    "SECRET_KEY": "s" * 48,
    "CARD_TOKEN_KEY": "k" * 48,
    "ADMIN_EMAIL": "admin@example.com",
    "ADMIN_PASSWORD": "AdminPass123",
    "RATE_LIMIT_PER_MINUTE": "100000",
    "LOGIN_RATE_LIMIT_PER_MINUTE": "100000",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app, seed_admin  # noqa: E402
from app.ratelimit import limiter  # noqa: E402

VISA = "4242424242424242"
DECLINED_CARD = "4000000000000002"
PASSWORD = "Passw0rdOK"


def card(**overrides):
    body = {"card_number": VISA, "expiry_month": 12, "expiry_year": 2035, "cvv": "123",
            "amount": 2500, "currency": "USD"}
    body.update(overrides)
    return body


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_admin(db)
    limiter.reset()
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def make_merchant(client):
    def _make(email="shop@example.com", name="Shop"):
        r = client.post("/auth/register", json={"name": name, "email": email, "password": PASSWORD})
        assert r.status_code == 201, r.text
        data = r.json()
        return {"id": data["merchant"]["id"], "api_key": data["api_key"],
                "headers": {"X-API-Key": data["api_key"]}}
    return _make


@pytest.fixture
def merchant(make_merchant):
    return make_merchant()


@pytest.fixture
def admin_headers(client):
    r = client.post("/auth/login", data={"username": "admin@example.com", "password": "AdminPass123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
