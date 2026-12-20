"""Settings come from environment variables only. No secrets are hard-coded, and the app
refuses to start if a secret is missing, too short, or still a placeholder."""
import os


def _require_secret(name: str, min_len: int = 32) -> str:
    value = os.environ.get(name, "")
    if len(value) < min_len or value.startswith("change-me"):
        raise RuntimeError(
            f"{name} must be set to a random value of at least {min_len} characters "
            "(run: python scripts/generate_env.py)"
        )
    return value


class Settings:
    def __init__(self) -> None:
        self.database_url = os.environ.get("DATABASE_URL", "")
        if not self.database_url:
            raise RuntimeError("DATABASE_URL is not set")
        self.secret_key = _require_secret("SECRET_KEY")
        self.card_token_key = _require_secret("CARD_TOKEN_KEY")
        self.jwt_algorithm = "HS256"
        self.access_token_expire_minutes = int(os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
        self.rate_limit_per_minute = int(os.environ.get("RATE_LIMIT_PER_MINUTE", "60"))
        self.login_rate_limit_per_minute = int(os.environ.get("LOGIN_RATE_LIMIT_PER_MINUTE", "10"))
        self.admin_email = os.environ.get("ADMIN_EMAIL", "").lower()
        self.admin_password = os.environ.get("ADMIN_PASSWORD", "")


settings = Settings()
