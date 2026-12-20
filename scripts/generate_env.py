"""Writes a .env with freshly generated random secrets (refuses to overwrite)."""
import pathlib
import secrets

path = pathlib.Path(__file__).resolve().parent.parent / ".env"
if path.exists():
    raise SystemExit(".env already exists - delete it first if you really want to regenerate.")

db_pw = secrets.token_urlsafe(24)
admin_pw = secrets.token_urlsafe(16) + "9"
path.write_text(f"""POSTGRES_USER=gateway
POSTGRES_PASSWORD={db_pw}
POSTGRES_DB=gateway
DATABASE_URL=postgresql+psycopg2://gateway:{db_pw}@db:5432/gateway
SECRET_KEY={secrets.token_hex(32)}
CARD_TOKEN_KEY={secrets.token_hex(32)}
ACCESS_TOKEN_EXPIRE_MINUTES=30
RATE_LIMIT_PER_MINUTE=60
LOGIN_RATE_LIMIT_PER_MINUTE=10
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD={admin_pw}
""")
print(f"Wrote {path}\nAdmin login: admin@example.com / {admin_pw}")
