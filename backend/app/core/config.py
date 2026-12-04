from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE_PATH = Path(__file__).resolve().parent.parent.parent / ".env"

class Settings(BaseSettings):

    app_name: str = "SmartRack API"
    app_version: str = "2.0.0"
    database_url: str = (
        "postgresql+psycopg://smartrack:smartrack_dev_pass@localhost:5433/smartrack"
    )
    test_database_url: str = (
        "postgresql+psycopg://smartrack:smartrack_dev_pass@localhost:5433/smartrack_test"
    )
    jwt_secret_key: str = "smartrack-nure-arkpz-lab2-dev-secret-key-2026"
    jwt_algorithm: str = "HS256"
    default_locale: str = "uk"
    default_timezone: str = "Europe/Kyiv"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-4-hydrogen"
    gemini_fallback_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_sec: float = 15.0
    backups_dir: str = "backups"

    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

settings = Settings()
