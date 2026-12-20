-- Payment gateway simulator: PostgreSQL DDL (Day 1)
-- Amounts are integers in minor units (cents). No column ever holds a full card number or CVV.

CREATE TABLE IF NOT EXISTS merchants (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name           VARCHAR(120) NOT NULL,
    email          VARCHAR(255) NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL,            -- bcrypt
    role           VARCHAR(20)  NOT NULL DEFAULT 'merchant' CHECK (role IN ('merchant','admin')),
    api_key_hash   VARCHAR(64)  NOT NULL UNIQUE,     -- SHA-256 of the API key; key itself never stored
    api_key_prefix VARCHAR(16)  NOT NULL,            -- e.g. sk_test_AbCd, to help merchants recognise a key
    is_active      BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS payments (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    merchant_id     UUID        NOT NULL REFERENCES merchants(id),
    amount          BIGINT      NOT NULL CHECK (amount > 0),
    currency        CHAR(3)     NOT NULL,
    status          VARCHAR(20) NOT NULL CHECK (status IN ('approved','declined','partially_refunded','refunded')),
    card_token      VARCHAR(64) NOT NULL,            -- HMAC-SHA256 token, not reversible
    card_masked     VARCHAR(25) NOT NULL,            -- '**** **** **** 4242'
    card_brand      VARCHAR(20) NOT NULL,
    description     VARCHAR(200),
    idempotency_key VARCHAR(64),
    request_hash    VARCHAR(64),
    refunded_amount BIGINT      NOT NULL DEFAULT 0 CHECK (refunded_amount >= 0 AND refunded_amount <= amount),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_payment_idem UNIQUE (merchant_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_payments_merchant_created ON payments (merchant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_payments_card_token ON payments (card_token);

CREATE TABLE IF NOT EXISTS refunds (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    payment_id  UUID        NOT NULL REFERENCES payments(id),
    merchant_id UUID        NOT NULL REFERENCES merchants(id),
    amount      BIGINT      NOT NULL CHECK (amount > 0),
    reason      VARCHAR(200),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_refunds_payment ON refunds (payment_id);
CREATE INDEX IF NOT EXISTS ix_refunds_created ON refunds (created_at);

CREATE TABLE IF NOT EXISTS settlements (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    merchant_id     UUID    NOT NULL REFERENCES merchants(id),
    currency        CHAR(3) NOT NULL,
    settlement_date DATE    NOT NULL,
    payment_count   INTEGER NOT NULL,
    gross_amount    BIGINT  NOT NULL,
    refund_amount   BIGINT  NOT NULL,
    net_amount      BIGINT  NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_settlement UNIQUE (merchant_id, currency, settlement_date)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id      UUID,                              -- no FK: logs must outlive merchants; NULL = system/anonymous
    actor_role    VARCHAR(20),
    action        VARCHAR(60) NOT NULL,              -- e.g. payment.create, payment.refund
    resource_type VARCHAR(40),
    resource_id   VARCHAR(64),
    ip_address    VARCHAR(45),
    details       JSONB,                             -- sanitised metadata only
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_audit_created ON audit_log (created_at DESC);
CREATE INDEX IF NOT EXISTS ix_audit_action ON audit_log (action);
CREATE INDEX IF NOT EXISTS ix_audit_actor ON audit_log (actor_id);

-- Audit log is append-only for the application: revoke UPDATE/DELETE from the app role in real deployments.
