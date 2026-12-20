import re
import uuid
from datetime import date, datetime, timezone

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.luhn import luhn_valid

ALLOWED_CURRENCIES = {"USD", "EUR", "GBP", "INR"}


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------
class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.lower()

    @field_validator("password")
    @classmethod
    def strong_password(cls, v: str) -> str:
        if not (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)):
            raise ValueError("password must contain letters and digits")
        if len(v.encode()) > 72:
            raise ValueError("password too long")
        return v


class MerchantOut(ORMModel):
    id: uuid.UUID
    name: str
    email: str
    role: str
    api_key_prefix: str
    created_at: datetime


class RegisterOut(BaseModel):
    merchant: MerchantOut
    api_key: str
    note: str = "Store this API key now. It is shown only once."


class ApiKeyOut(BaseModel):
    api_key: str
    note: str = "Store this API key now. It is shown only once; the old key no longer works."


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- payments ----------
class PaymentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    card_number: str
    expiry_month: int = Field(ge=1, le=12)
    expiry_year: int = Field(ge=2000, le=2100)
    cvv: str = Field(pattern=r"^\d{3,4}$")
    amount: int = Field(gt=0, le=10_000_000, description="Minor units, e.g. 2500 = 25.00")
    currency: str = Field(min_length=3, max_length=3)
    description: str | None = Field(default=None, max_length=200)

    @field_validator("card_number")
    @classmethod
    def validate_card(cls, v: str) -> str:
        digits = re.sub(r"[ -]", "", v)
        if not digits.isdigit() or not 13 <= len(digits) <= 19:
            raise ValueError("card number must be 13-19 digits")
        if not luhn_valid(digits):
            raise ValueError("card number failed the Luhn check")
        return digits

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        v = v.upper()
        if v not in ALLOWED_CURRENCIES:
            raise ValueError(f"currency must be one of {sorted(ALLOWED_CURRENCIES)}")
        return v

    @model_validator(mode="after")
    def not_expired(self):
        now = datetime.now(timezone.utc)
        if (self.expiry_year, self.expiry_month) < (now.year, now.month):
            raise ValueError("card is expired")
        return self


class PaymentOut(ORMModel):
    id: uuid.UUID
    amount: int
    currency: str
    status: str
    card_masked: str
    card_brand: str
    card_token: str
    description: str | None
    refunded_amount: int
    created_at: datetime


class RefundCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: int | None = Field(default=None, gt=0, description="Omit for a full refund of the remaining balance")
    reason: str | None = Field(default=None, max_length=200)


class RefundOut(ORMModel):
    id: uuid.UUID
    payment_id: uuid.UUID
    amount: int
    reason: str | None
    created_at: datetime
    payment_status: str | None = None
    payment_refunded_amount: int | None = None


# ---------- admin / settlement ----------
class SettlementOut(ORMModel):
    id: uuid.UUID
    merchant_id: uuid.UUID
    currency: str
    settlement_date: date
    payment_count: int
    gross_amount: int
    refund_amount: int
    net_amount: int


class AuditLogOut(ORMModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    actor_role: str | None
    action: str
    resource_type: str | None
    resource_id: str | None
    ip_address: str | None
    details: dict | None
    created_at: datetime
