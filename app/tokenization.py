"""Card tokenisation and masking.

The token is an HMAC-SHA256 of the card number under a server-side key (CARD_TOKEN_KEY).
It is deterministic (the same card always maps to the same token, useful for fraud checks)
but cannot be reversed to the card number without brute-forcing the key. A real gateway
would store the PAN in an encrypted vault (HSM/KMS); this simulator stores nothing at all.
"""
import hashlib
import hmac

from app.config import settings

# Test numbers that the simulator declines (mirrors how real gateways expose test cards).
DECLINE_TEST_CARDS = {"4000000000000002"}


def tokenize(pan: str) -> str:
    digest = hmac.new(settings.card_token_key.encode(), pan.encode(), hashlib.sha256).hexdigest()
    return "tok_" + digest[:40]


def mask(pan: str) -> str:
    return f"**** **** **** {pan[-4:]}"


def detect_brand(pan: str) -> str:
    if pan.startswith("4"):
        return "visa"
    if pan[:2] in {"34", "37"}:
        return "amex"
    if pan[:2] in {"51", "52", "53", "54", "55"} or (pan[:4].isdigit() and 2221 <= int(pan[:4]) <= 2720):
        return "mastercard"
    return "unknown"
