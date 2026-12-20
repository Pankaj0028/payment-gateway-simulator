from tests.conftest import DECLINED_CARD, card


def _pay(client, m, **kw):
    return client.post("/payments", json=card(**kw), headers=m["headers"]).json()["id"]


def test_full_refund_default(client, merchant):
    pid = _pay(client, merchant, amount=5000)
    r = client.post(f"/payments/{pid}/refund", json={}, headers=merchant["headers"])
    assert r.status_code == 201
    assert r.json()["amount"] == 5000 and r.json()["payment_status"] == "refunded"
    assert client.get(f"/payments/{pid}", headers=merchant["headers"]).json()["status"] == "refunded"


def test_partial_refunds_then_over_refund_blocked(client, merchant):
    pid = _pay(client, merchant, amount=5000)
    h = merchant["headers"]
    r1 = client.post(f"/payments/{pid}/refund", json={"amount": 2000}, headers=h)
    assert r1.json()["payment_status"] == "partially_refunded"
    assert client.post(f"/payments/{pid}/refund", json={"amount": 3001}, headers=h).status_code == 409
    r3 = client.post(f"/payments/{pid}/refund", json={"amount": 3000}, headers=h)
    assert r3.json()["payment_status"] == "refunded"
    assert client.post(f"/payments/{pid}/refund", json={"amount": 1}, headers=h).status_code == 409


def test_cannot_refund_declined_payment(client, merchant):
    pid = _pay(client, merchant, card_number=DECLINED_CARD)
    assert client.post(f"/payments/{pid}/refund", json={}, headers=merchant["headers"]).status_code == 409


def test_cannot_refund_other_merchants_payment(client, make_merchant):
    a, b = make_merchant("a@example.com"), make_merchant("b@example.com")
    pid = _pay(client, a)
    assert client.post(f"/payments/{pid}/refund", json={}, headers=b["headers"]).status_code == 404


def test_refund_validation(client, merchant):
    pid = _pay(client, merchant)
    assert client.post(f"/payments/{pid}/refund", json={"amount": -1}, headers=merchant["headers"]).status_code == 422
