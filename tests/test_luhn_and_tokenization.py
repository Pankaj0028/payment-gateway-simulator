import pytest

from app.luhn import luhn_valid
from app.tokenization import detect_brand, mask, tokenize


@pytest.mark.parametrize("pan", ["4242424242424242", "5555555555554444", "378282246310005"])
def test_luhn_accepts_valid_test_cards(pan):
    assert luhn_valid(pan)


@pytest.mark.parametrize("pan", ["4242424242424241", "1234567812345678", "", "4242abcd42424242"])
def test_luhn_rejects_invalid(pan):
    assert not luhn_valid(pan)


def test_mask_shows_only_last_four():
    assert mask("4242424242424242") == "**** **** **** 4242"


def test_token_is_deterministic_and_hides_pan():
    t1, t2 = tokenize("4242424242424242"), tokenize("4242424242424242")
    assert t1 == t2 and t1.startswith("tok_")
    assert "4242424242424242" not in t1
    assert tokenize("5555555555554444") != t1


def test_brand_detection():
    assert detect_brand("4242424242424242") == "visa"
    assert detect_brand("5555555555554444") == "mastercard"
    assert detect_brand("378282246310005") == "amex"
