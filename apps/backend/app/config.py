from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_config_path = Path(__file__).resolve()
_repository_env_file = _config_path.parents[3] / ".env" if len(_config_path.parents) > 3 else None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_repository_env_file,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://pipelinepilot:local-development-only@localhost:5432/pipelinepilot"
    github_webhook_secret: SecretStr | None = None
    github_allowed_repository: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
