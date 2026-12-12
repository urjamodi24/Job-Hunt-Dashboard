# Loads app settings from environment variables and the .env file.
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Read ../.env (run from backend/); ignore keys we don't declare, like MYSQL_*.
    # If the file is missing (CI, Docker), real environment variables are used instead.
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    # Required: the app fails at startup if DATABASE_URL is missing.
    database_url: str
    # Separate database for pytest, so tests never wipe your real data.
    test_database_url: str | None = None
    # True for hosted databases that require TLS (TiDB Cloud). Local Docker MySQL: False.
    db_ssl: bool = False
    # Optional, with a default: "development" or "production".
    app_env: str = "development"
    # Comma-separated list of browser origins allowed to call the API (the Vite dev server).
    cors_origins: str = "http://localhost:5173"

    # --- Auth (Step 2) ---
    # Required: signs access tokens. Anyone who knows it can forge a login, so it lives in .env.
    jwt_secret: str = Field(min_length=32)
    # Short-lived access token: a stolen one stops working within minutes.
    access_token_minutes: int = 15
    # Long-lived refresh token in an httpOnly cookie, rotated on every use.
    refresh_token_days: int = 14
    # Secure cookies only travel over HTTPS. False for http://localhost, True in production.
    cookie_secure: bool = False
    # "lax" works when the site and API share a domain (localhost). A frontend and API on
    # different domains in production need "none" (which also requires cookie_secure=True).
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # --- Observability and limits (Step 5) ---
    # Sentry error tracking turns on only when a DSN is set. Blank = off (local, CI, tests).
    sentry_dsn: str = ""
    log_level: str = "INFO"
    # Off only for local load tests that measure raw speed (see loadtest/README.md).
    rate_limit_enabled: bool = True

    # --- Chaos testing (Step 4) ---
    # Fraction (0 to 1) of extension saves that fail on purpose: half get a 503 before
    # saving, half are saved and then answered with a 503 (a "lost response"). 0 = off.
    # Only for the local chaos test (scripts/chaos_outbox.py); never set it in production.
    fault_rate: float = Field(default=0.0, ge=0.0, le=1.0)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


# One shared instance, imported everywhere as `from app.config import settings`.
settings = Settings()
