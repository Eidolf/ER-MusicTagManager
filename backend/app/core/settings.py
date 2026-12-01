import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "ER-MusicTagManager"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"

    # Paths
    INPUT_DIR: Path = Path("/data/input")
    OUTPUT_DIR: Path = Path("/data/output")
    ALLOWED_ROOTS: list[Path] = []
    CACHE_DIR: Path = Path(os.getenv("ER_CACHE_DIR", "/tmp/er_musictagmanager_cache"))
    UNDO_JOURNAL_DIR: Path = Path(os.getenv("ER_UNDO_DIR", "/tmp/er_musictagmanager_undo"))

    # Safety & Behavior
    SAFE_MODE_DEFAULT: bool = True
    ALLOW_SHUTDOWN: bool | None = None
    SHUTDOWN_TOKEN: str | None = None

    # MusicBrainz
    MUSICBRAINZ_USER_AGENT: str = "ER-MusicTagManager/2026.3.5 ( https://github.com/Eidolf/ER-MusicTagManager )"
    MUSICBRAINZ_RATE_LIMIT_SECONDS: float = 1.1

    # Cors
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://localhost:13011",
        "http://127.0.0.1:13010",
    ]

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
