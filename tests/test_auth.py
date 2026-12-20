from tests.conftest import PASSWORD


def test_register_returns_api_key_once_and_no_password(client):
    r = client.post("/auth/register", json={"name": "A", "email": "a@example.com", "password": PASSWORD})
    assert r.status_code == 201
    body = r.json()
    assert body["api_key"].startswith("sk_test_")
    assert "password" not in body["merchant"] and "password_hash" not in body["merchant"]
    assert body["merchant"]["role"] == "merchant"


def test_duplicate_email_conflict(client, merchant):
    r = client.post("/auth/register", json={"name": "B", "email": "SHOP@example.com", "password": PASSWORD})
    assert r.status_code == 409


def test_weak_password_rejected(client):
    r = client.post("/auth/register", json={"name": "A", "email": "w@example.com", "password": "short"})
    assert r.status_code == 422
    r = client.post("/auth/register", json={"name": "A", "email": "w@example.com", "password": "onlyletters"})
    assert r.status_code == 422


def test_password_is_stored_hashed(client, merchant):
    from app.database import SessionLocal
    from app.models import Merchant
    with SessionLocal() as db:
        m = db.query(Merchant).filter_by(email="shop@example.com").one()
        assert m.password_hash != PASSWORD and m.password_hash.startswith("$2")
        assert m.api_key_hash != merchant["api_key"]


def test_login_and_me_with_jwt(client, merchant):
    r = client.post("/auth/login", data={"username": "shop@example.com", "password": PASSWORD})
    assert r.status_code == 200
    token = r.json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "shop@example.com"


def test_login_wrong_password(client, merchant):
    r = client.post("/auth/login", data={"username": "shop@example.com", "password": "wrong-pass-1"})
    assert r.status_code == 401


def test_me_with_api_key(client, merchant):
    assert client.get("/auth/me", headers=merchant["headers"]).status_code == 200


def test_invalid_credentials_rejected(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get("/auth/me", headers={"X-API-Key": "sk_test_nope"}).status_code == 401


def test_rotate_api_key_invalidates_old_key(client, merchant):
    r = client.post("/auth/api-key/rotate", headers=merchant["headers"])
    assert r.status_code == 200
    assert client.get("/auth/me", headers=merchant["headers"]).status_code == 401
    assert client.get("/auth/me", headers={"X-API-Key": r.json()["api_key"]}).status_code == 200


def test_rbac_merchant_cannot_use_admin_endpoints(client, merchant, admin_headers):
    assert client.get("/admin/audit-logs", headers=merchant["headers"]).status_code == 403
    assert client.get("/admin/audit-logs", headers=admin_headers).status_code == 200


def test_admin_cannot_create_payments(client, admin_headers):
    from tests.conftest import card
    assert client.post("/payments", json=card(), headers=admin_headers).status_code == 403
