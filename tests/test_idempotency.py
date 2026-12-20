from app.database import SessionLocal
from app.models import Payment
from tests.conftest import card


def _count():
    with SessionLocal() as db:
        return db.query(Payment).count()


def test_same_key_creates_one_payment(client, merchant):
    h = {**merchant["headers"], "Idempotency-Key": "order-1001"}
    first = client.post("/payments", json=card(), headers=h)
    second = client.post("/payments", json=card(), headers=h)
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert second.headers["Idempotent-Replayed"] == "true"
    assert _count() == 1


def test_same_key_different_body_conflicts(client, merchant):
    h = {**merchant["headers"], "Idempotency-Key": "order-1002"}
    assert client.post("/payments", json=card(amount=1000), headers=h).status_code == 201
    assert client.post("/payments", json=card(amount=2000), headers=h).status_code == 409
    assert _count() == 1


def test_no_key_creates_separate_payments(client, merchant):
    client.post("/payments", json=card(), headers=merchant["headers"])
    client.post("/payments", json=card(), headers=merchant["headers"])
    assert _count() == 2


def test_keys_are_scoped_per_merchant(client, make_merchant):
    a, b = make_merchant("a@example.com"), make_merchant("b@example.com")
    ra = client.post("/payments", json=card(), headers={**a["headers"], "Idempotency-Key": "k1"})
    rb = client.post("/payments", json=card(), headers={**b["headers"], "Idempotency-Key": "k1"})
    assert ra.status_code == rb.status_code == 201 and ra.json()["id"] != rb.json()["id"]
