# Loads app settings from environment variables and the .env file.
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Read ../.env (run from backend/); ignore keys we don't declare, like MYSQL_*.
    # If the file is missing (CI, Docker), real environment variables are used instead.
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    # Required: the app fails at startup if DATABASE_URL is missing.
    database_url: str
    # Separate database for pytest, so tests never wipe your real data.
    test_database_url: str | None = None
    # Optional, with a default: "development" or "production".
    app_env: str = "development"
    # Comma-separated list of browser origins allowed to call the API (the Vite dev server).
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


# One shared instance, imported everywhere as `from app.config import settings`.
settings = Settings()
