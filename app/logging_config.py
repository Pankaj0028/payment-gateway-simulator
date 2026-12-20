"""Log redaction: any Luhn-valid 13-19 digit number is replaced before it reaches a log handler.
This is a safety net; the primary control is that the code never logs request bodies or card data.
"""
import logging
import re

from app.luhn import luhn_valid

PAN_RE = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")


def redact(text: str) -> str:
    def _sub(match: re.Match) -> str:
        digits = re.sub(r"\D", "", match.group())
        if 13 <= len(digits) <= 19 and luhn_valid(digits):
            return "[REDACTED_PAN]"
        return match.group()

    return PAN_RE.sub(_sub, text)


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Redact the message template without destroying its formatting arguments.
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)

        # Preserve the original argument structure required by formatters,
        # including Uvicorn's five-argument access-log formatter.
        if isinstance(record.args, tuple):
            record.args = tuple(
                redact(value) if isinstance(value, str) else value
                for value in record.args
            )
        elif isinstance(record.args, dict):
            record.args = {
                key: redact(value) if isinstance(value, str) else value
                for key, value in record.args.items()
            }

        return True


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )

    for name in ("", "uvicorn", "uvicorn.access", "uvicorn.error"):
        logger = logging.getLogger(name)

        for handler in logger.handlers:
            if not any(
                isinstance(f, RedactingFilter)
                for f in handler.filters
            ):
                handler.addFilter(RedactingFilter())
