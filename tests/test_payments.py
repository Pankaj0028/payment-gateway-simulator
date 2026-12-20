from sqlalchemy import text

from app.database import SessionLocal
from tests.conftest import DECLINED_CARD, VISA, card


def test_create_payment_approved_and_masked(client, merchant):
    r = client.post("/payments", json=card(), headers=merchant["headers"])
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "approved"
    assert body["card_masked"] == "**** **** **** 4242"
    assert body["card_token"].startswith("tok_")
    assert VISA not in r.text and "cvv" not in r.text.lower()


def test_card_number_with_spaces_accepted(client, merchant):
    r = client.post("/payments", json=card(card_number="4242 4242 4242 4242"), headers=merchant["headers"])
    assert r.status_code == 201


def test_full_card_number_and_cvv_never_stored(client, merchant):
    client.post("/payments", json=card(cvv="987"), headers=merchant["headers"])
    with SessionLocal() as db:
        dump = ""
        for table in ("payments", "audit_log", "merchants", "refunds"):
            dump += str(db.execute(text(f"select * from {table}")).all())
    assert VISA not in dump
    assert "'987'" not in dump


def test_luhn_failure_rejected_without_echoing_card(client, merchant):
    bad = "4242424242424241"
    r = client.post("/payments", json=card(card_number=bad), headers=merchant["headers"])
    assert r.status_code == 422
    assert bad not in r.text


def test_declined_test_card(client, merchant):
    r = client.post("/payments", json=card(card_number=DECLINED_CARD), headers=merchant["headers"])
    assert r.status_code == 201 and r.json()["status"] == "declined"


def test_expired_card_rejected(client, merchant):
    r = client.post("/payments", json=card(expiry_year=2020), headers=merchant["headers"])
    assert r.status_code == 422


def test_input_validation(client, merchant):
    h = merchant["headers"]
    assert client.post("/payments", json=card(amount=0), headers=h).status_code == 422
    assert client.post("/payments", json=card(amount=-5), headers=h).status_code == 422
    assert client.post("/payments", json=card(currency="XYZ"), headers=h).status_code == 422
    assert client.post("/payments", json=card(cvv="12"), headers=h).status_code == 422
    assert client.post("/payments", json={**card(), "unexpected": 1}, headers=h).status_code == 422


def test_payment_requires_auth(client):
    assert client.post("/payments", json=card()).status_code == 401


def test_get_and_list_are_scoped_to_merchant(client, make_merchant):
    a, b = make_merchant("a@example.com"), make_merchant("b@example.com")
    pid = client.post("/payments", json=card(), headers=a["headers"]).json()["id"]
    assert client.get(f"/payments/{pid}", headers=a["headers"]).status_code == 200
    assert client.get(f"/payments/{pid}", headers=b["headers"]).status_code == 404
    assert len(client.get("/payments", headers=a["headers"]).json()) == 1
    assert client.get("/payments", headers=b["headers"]).json() == []


def test_admin_can_view_any_payment(client, merchant, admin_headers):
    pid = client.post("/payments", json=card(), headers=merchant["headers"]).json()["id"]
    assert client.get(f"/payments/{pid}", headers=admin_headers).status_code == 200


def test_no_card_data_in_logs(client, merchant, caplog):
    import logging
    with caplog.at_level(logging.DEBUG):
        client.post("/payments", json=card(), headers=merchant["headers"])
        client.post("/payments", json=card(card_number="4242424242424241"), headers=merchant["headers"])
    assert VISA not in caplog.text and "4242424242424241" not in caplog.text
