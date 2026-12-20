def luhn_valid(number: str) -> bool:
    """Luhn mod-10 checksum. Catches typos; it does NOT prove the card exists."""
    if not number or not number.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0
