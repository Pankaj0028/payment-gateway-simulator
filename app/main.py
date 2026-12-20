import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.logging_config import configure_logging
from app.models import ROLE_ADMIN, Merchant
from app.ratelimit import limiter
from app.routers import admin, auth, payments, settlements
from app.security import generate_api_key, hash_password

configure_logging()
log = logging.getLogger("gateway")


def seed_admin(db: Session) -> None:
    if not settings.admin_email or not settings.admin_password:
        return
    if db.scalar(select(Merchant).where(Merchant.email == settings.admin_email)):
        return
    _, key_hash, prefix = generate_api_key()  # admin API key is unused; admin logs in with JWT
    db.add(Merchant(name="Administrator", email=settings.admin_email, role=ROLE_ADMIN,
                    password_hash=hash_password(settings.admin_password),
                    api_key_hash=key_hash, api_key_prefix=prefix))
    db.commit()
    log.info("bootstrap admin created")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()  # re-apply once uvicorn has installed its handlers
    Base.metadata.create_all(engine)  # no-op when sql/schema.sql already created the tables
    with SessionLocal() as db:
        seed_admin(db)
    yield


app = FastAPI(
    title="Payment Gateway Simulator",
    description="Educational, PCI DSS-aligned payment API. **Test card data only - never use real cards.**\n\n"
                "Test cards: `4242424242424242` (approved), `4000000000000002` (declined).",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    # FastAPI's default 422 echoes the submitted input back - which could include a card number.
    errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.middleware("http")
async def security_and_rate_limit(request: Request, call_next):
    if request.url.path != "/health":
        ip = request.client.host if request.client else "unknown"
        is_login = request.url.path == "/auth/login"
        limit = settings.login_rate_limit_per_minute if is_login else settings.rate_limit_per_minute
        allowed, retry_after = limiter.allow(f"{'login' if is_login else 'api'}:{ip}", limit)
        if not allowed:
            return JSONResponse(status_code=429, content={"detail": "Too many requests"},
                                headers={"Retry-After": str(retry_after)})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


app.include_router(auth.router)
app.include_router(payments.router)
app.include_router(settlements.router)
app.include_router(admin.router)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}
