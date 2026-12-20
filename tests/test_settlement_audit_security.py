import logging
from datetime import datetime, timedelta, timezone

from app.config import settings
from app.database import SessionLocal
from app.logging_config import redact
from app.models import Payment
from tests.conftest import DECLINED_CARD, card


def _today():
    return datetime.now(timezone.utc).date().isoformat()


def test_settlement_totals_per_merchant(client, make_merchant, admin_headers):
    a, b = make_merchant("a@example.com"), make_merchant("b@example.com")
    client.post("/payments", json=card(amount=1000), headers=a["headers"])
    pid = client.post("/payments", json=card(amount=3000), headers=a["headers"]).json()["id"]
    client.post("/payments", json=card(card_number=DECLINED_CARD, amount=999), headers=a["headers"])
    client.post("/payments", json=card(amount=700), headers=b["headers"])
    client.post(f"/payments/{pid}/refund", json={"amount": 500}, headers=a["headers"])

    r = client.post(f"/settlements/run?day={_today()}", headers=admin_headers)
    assert r.status_code == 200
    rows = {x["merchant_id"]: x for x in r.json()}
    assert rows[a["id"]]["gross_amount"] == 4000      # declined excluded
    assert rows[a["id"]]["refund_amount"] == 500
    assert rows[a["id"]]["net_amount"] == 3500
    assert rows[a["id"]]["payment_count"] == 2
    assert rows[b["id"]]["net_amount"] == 700


def test_settlement_rerun_is_idempotent_and_scoped(client, make_merchant, admin_headers):
    a, b = make_merchant("a@example.com"), make_merchant("b@example.com")
    client.post("/payments", json=card(), headers=a["headers"])
    client.post("/payments", json=card(), headers=b["headers"])
    for _ in range(2):
        client.post(f"/settlements/run?day={_today()}", headers=admin_headers)
    assert len(client.get("/settlements", headers=admin_headers).json()) == 2
    assert len(client.get("/settlements", headers=a["headers"]).json()) == 1


def test_settlement_only_counts_requested_day(client, merchant, admin_headers):
    pid = client.post("/payments", json=card(), headers=merchant["headers"]).json()["id"]
    with SessionLocal() as db:
        p = db.get(Payment, __import__("uuid").UUID(pid))
        p.created_at = datetime.now(timezone.utc) - timedelta(days=3)
        db.commit()
    assert client.post(f"/settlements/run?day={_today()}", headers=admin_headers).json() == []


def test_settlement_admin_only_and_no_future(client, merchant, admin_headers):
    assert client.post("/settlements/run", headers=merchant["headers"]).status_code == 403
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
    assert client.post(f"/settlements/run?day={tomorrow}", headers=admin_headers).status_code == 400


def test_audit_log_records_who_what_when(client, merchant, admin_headers):
    pid = client.post("/payments", json=card(), headers=merchant["headers"]).json()["id"]
    client.post(f"/payments/{pid}/refund", json={}, headers=merchant["headers"])
    logs = client.get("/admin/audit-logs", headers=admin_headers).json()
    actions = {entry["action"] for entry in logs}
    assert {"merchant.register", "payment.create", "payment.refund"} <= actions
    create = next(e for e in logs if e["action"] == "payment.create")
    assert create["actor_id"] == merchant["id"] and create["actor_role"] == "merchant"
    assert create["resource_id"] == pid and create["created_at"]
    assert create["details"]["card_masked"] == "**** **** **** 4242"


def test_failed_login_is_audited_and_logs_hold_no_card_data(client, merchant, admin_headers):
    client.post("/auth/login", data={"username": "shop@example.com", "password": "bad-pass-123"})
    client.post("/payments", json=card(), headers=merchant["headers"])
    logs = client.get("/admin/audit-logs", headers=admin_headers).json()
    assert any(e["action"] == "auth.login_failed" for e in logs)
    assert "4242424242424242" not in str(logs)


def test_log_redaction_filter():
    assert redact("charge for 4242 4242 4242 4242 failed") == "charge for [REDACTED_PAN] failed"
    assert redact("pan=4242424242424242;") == "pan=[REDACTED_PAN];"
    assert redact("order 1234567812345678") == "order 1234567812345678"  # not Luhn-valid: untouched


def test_redacting_filter_on_log_record():
    from app.logging_config import RedactingFilter
    rec = logging.LogRecord("x", logging.INFO, "f", 1, "card %s", ("4242424242424242",), None)
    RedactingFilter().filter(rec)
    assert "4242424242424242" not in rec.getMessage()


def test_rate_limiting(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 3)
    codes = [client.get("/auth/me").status_code for _ in range(5)]
    assert codes[:3] == [401, 401, 401] and codes[3] == 429
    assert "Retry-After" in client.get("/auth/me").headers


def test_login_rate_limiting(client, monkeypatch):
    monkeypatch.setattr(settings, "login_rate_limit_per_minute", 2)
    codes = [client.post("/auth/login", data={"username": "x@example.com", "password": "nope-1234"}).status_code
             for _ in range(4)]
    assert codes == [401, 401, 429, 429]


def test_security_headers_and_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert "max-age" in r.headers["Strict-Transport-Security"]
    assert client.get("/docs").status_code == 200
