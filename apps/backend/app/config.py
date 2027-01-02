from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_config_path = Path(__file__).resolve()
_backend_dir = _config_path.parents[1]
_repository_root = _config_path.parents[3] if len(_config_path.parents) > 3 else _backend_dir
_repository_env_file = _repository_root / ".env" if (_repository_root / ".env").exists() else None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_repository_env_file,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://pipelinepilot:local-development-only@localhost:5432/pipelinepilot"
    loki_url: str = "http://localhost:3100"
    github_webhook_secret: SecretStr | None = None
    github_allowed_repository: str | None = None
    github_app_id: str | None = None
    github_private_key_path: str | None = None
    github_private_key: SecretStr | None = None
    log_retention_days: int = 14
    event_retention_days: int = 30
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4.1-mini"
    jev_classifier_provider: str = "deterministic"
    jev_high_confidence_threshold: float = 0.80
    jev_medium_confidence_threshold: float = 0.50
    llm_provider: str = "ollama"
    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_model: str = "qwen2.5-coder:7b"
    llm_temperature: float = 0.1
    llm_connect_timeout_seconds: float = 5.0
    llm_request_timeout_seconds: float = 240.0
    llm_max_tokens: int = 1024
    llm_num_ctx: int = 3072
    investigation_max_retries: int = 2
    investigation_timeout_seconds: float = 900.0
    investigation_auto_run: bool = True

    def resolve_private_key_pem(self) -> str | None:
        """Load the GitHub App PEM key from inline env or a resolved file path."""
        if self.github_private_key and self.github_private_key.get_secret_value().strip():
            return self.github_private_key.get_secret_value().replace("\\n", "\n")

        if not self.github_private_key_path:
            return None

        raw = Path(self.github_private_key_path.strip())
        candidates = [
            raw,
            _repository_root / raw,
            _backend_dir / raw,
            Path("/app/secrets") / raw.name,
            _backend_dir / "secrets" / raw.name,
        ]
        for candidate in candidates:
            if candidate.is_file():
                return candidate.read_text(encoding="utf-8")
        return None

    @property
    def github_app_configured(self) -> bool:
        return bool(self.github_app_id and self.github_app_id.strip() and self.resolve_private_key_pem())


@lru_cache
def get_settings() -> Settings:
    return Settings()
