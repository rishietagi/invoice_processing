"""Application settings, read from the repo-root `.env` locally and from
environment variables when deployed. Secrets never leave the server."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
# Inside backend/ because only that folder is deployed to Vercel (D-035).
SAMPLES_DIR = Path(__file__).resolve().parents[1] / "samples"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_fallback_model: str = ""

    database_url: str = ""
    frontend_origin: str = "http://localhost:3000"
    samples_dir: str = str(SAMPLES_DIR)  # demo invoices offered in the UI's sample picker

    @property
    def sqlalchemy_url(self) -> str:
        """Neon gives a `postgresql://` URL; SQLAlchemy needs the psycopg 3 driver named."""
        url = self.database_url
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
