# Secure Payment Processing API (Payment Gateway Simulator)

A FastAPI backend that lets merchants take card payments the way a payment gateway does: tokenised cards,
idempotent charges, refunds, daily settlement, and a full audit trail.

> **Test data only.** Never send real card numbers. Test cards: `4242424242424242` (approved), `4000000000000002` (declined).

**Stack:** Python 3.12, FastAPI, PostgreSQL 16, SQLAlchemy 2, JWT (PyJWT), bcrypt, APScheduler, Pytest, Docker Compose.

## Quick start

```bash
python scripts/generate_env.py     # writes .env with random secrets (prints the admin password)
docker compose up --build
```

- Swagger UI: http://localhost:8000/docs  (use **Authorize** with `X-API-Key`, or log in via `/auth/login`)
- The `db` container loads `sql/schema.sql` on first start; the `scheduler` container runs settlement daily at 00:05 UTC.

### Try it

```bash
# 1. Register a merchant (the API key is shown only once)
curl -s localhost:8000/auth/register -H 'Content-Type: application/json' \
  -d '{"name":"Acme","email":"acme@example.com","password":"Passw0rdOK"}'

# 2. Take a payment (retry-safe thanks to the Idempotency-Key header)
curl -s localhost:8000/payments -H "X-API-Key: sk_test_..." -H "Idempotency-Key: order-1001" \
  -H 'Content-Type: application/json' \
  -d '{"card_number":"4242 4242 4242 4242","expiry_month":12,"expiry_year":2035,"cvv":"123","amount":2500,"currency":"USD"}'

# 3. Refund (partial or full)
curl -s -X POST localhost:8000/payments/<id>/refund -H "X-API-Key: sk_test_..." \
  -H 'Content-Type: application/json' -d '{"amount":1000,"reason":"damaged item"}'
```

## Endpoints

| Method & path | Who | Purpose |
|---|---|---|
| `POST /auth/register` | public | Create merchant, returns API key once |
| `POST /auth/login` | public | Email + password, returns JWT |
| `GET /auth/me`, `POST /auth/api-key/rotate` | authenticated | Profile, rotate API key |
| `POST /payments` | merchant | Create payment (`Idempotency-Key` header optional but recommended) |
| `GET /payments`, `GET /payments/{id}` | merchant (own) / admin (all) | Read payments |
| `POST /payments/{id}/refund` | merchant | Full or partial refund |
| `GET /settlements` | merchant (own) / admin (all) | Daily totals |
| `POST /settlements/run?day=YYYY-MM-DD` | admin | Run settlement manually |
| `GET /admin/audit-logs` | admin | Who did what and when |
| `GET /health` | public | Liveness |

Amounts are integers in minor units (2500 = 25.00). Authentication accepts either `Authorization: Bearer <jwt>` or `X-API-Key`.

## Design notes

- **Tokenisation:** `card_token = "tok_" + HMAC-SHA256(CARD_TOKEN_KEY, PAN)`. Only the token, brand and masked number (`**** **** **** 4242`) are stored. The PAN and CVV exist in memory for the duration of one request.
- **Idempotency:** unique constraint `(merchant_id, idempotency_key)` plus a hash of the request. Same key + same body returns the original payment (HTTP 200, `Idempotent-Replayed: true`); same key + different body returns 409. A race between two identical requests is resolved by the constraint, and the loser returns the winner's payment.
- **Refunds:** the payment row is locked (`SELECT ... FOR UPDATE`) so concurrent refunds cannot exceed the paid amount. Status moves `approved -> partially_refunded -> refunded`.
- **Settlement:** per merchant and currency, sums non-declined payments created that UTC day, minus refunds issued that day. Re-running a day replaces its rows.
- **Audit log:** written in the same transaction as the action it records (actor, role, action, resource, IP, sanitised details, timestamp).

## PCI DSS practices followed

| Practice | Where |
|---|---|
| Don't store sensitive card data (Req. 3) | PAN never persisted; CVV never persisted; only token + last 4 (`app/tokenization.py`); test `test_full_card_number_and_cvv_never_stored` scans the DB |
| Mask PAN when displayed (3.4) | `**** **** **** 4242` everywhere |
| Keep card data out of logs | No request-body logging; `RedactingFilter` redacts any Luhn-valid 13-19 digit number; 422 handler removes echoed input |
| Strong credential storage (Req. 8) | bcrypt password hashes; API keys stored as SHA-256 hashes; password policy |
| Secrets not in code | Env vars only; app refuses to start with missing/placeholder secrets; `.env` git-ignored |
| Least privilege / RBAC (Req. 7) | merchant vs admin; role read from DB; merchants only see their own data |
| Input validation (Req. 6) | Pydantic: Luhn, expiry, currency allow-list, amount bounds, `extra="forbid"` |
| Logging and monitoring (Req. 10) | Append-only audit log incl. failed logins |
| Brute-force protection | Per-IP rate limit, stricter on `/auth/login`; constant-time-ish login for unknown emails |
| Encrypt in transit (Req. 4) | Terminate TLS in front of the API (below); HSTS header set |
| Secure defaults | Non-root container, `Cache-Control: no-store`, `nosniff`, `X-Frame-Options` |

### HTTPS

The app speaks HTTP behind a reverse proxy that terminates TLS. Example Caddy config (automatic certificates):

```
payments.example.com {
    reverse_proxy api:8000
}
```

Never expose port 8000 directly in production; add `RATE_LIMIT` at the proxy as well.

### Honest limits of this simulator

Not a PCI-certified system. Production would add: an encrypted vault/HSM for real PANs (or a PSP's tokens), Redis-backed rate limiting, DB roles with INSERT-only access to `audit_log`, secrets manager, Alembic migrations, refresh tokens, and `X-Forwarded-For` handling behind the proxy.

## Tests

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q          # 52 tests; run on in-memory SQLite, no Docker needed
```

Covers Luhn, tokenisation, auth/RBAC, payments, idempotency, refunds, settlement, audit log, log redaction, rate limiting, headers.

## Project layout

```
app/            main.py, models.py, schemas.py, security.py, deps.py, audit.py, settlement.py,
                scheduler.py, tokenization.py, luhn.py, logging_config.py, ratelimit.py, routers/
sql/schema.sql  PostgreSQL DDL
tests/          pytest suite
scripts/        generate_env.py
```

## Interview talking points

- **Why tokenise instead of storing card numbers?** A database leak then exposes nothing that can be charged or reused, and most of your systems fall out of PCI scope. The token is useless without the key, and masking keeps the last 4 for support and receipts.
- **What is PCI DSS?** The Payment Card Industry Data Security Standard: ~12 requirements covering network security, protecting stored cardholder data, encryption in transit, access control, monitoring and testing. Applies to anyone who stores, processes or transmits card data.
- **What problem does an idempotency key solve?** Retries after timeouts or double-clicks. The client reuses the key, the server returns the first result instead of charging twice. The DB unique constraint makes it safe under concurrency.
- **How do you stop card numbers appearing in logs?** Don't log bodies, strip validation-error echoes, redact Luhn-valid digit runs in a logging filter as a safety net, and test it.
