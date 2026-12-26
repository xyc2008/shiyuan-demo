from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "拾愿 Shiyuan API"
    database_url: str = f"sqlite:///{(BASE_DIR / 'shiyuan_demo.db').as_posix()}"
    secret_key: str = "dev-only-secret-change-me"
    demo_mode: bool = True

    llm_enabled: bool = False
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_timeout_seconds: float = 20.0
    llm_max_retries: int = 1
    prompt_version: str = "wish-parse-v1"

    asr_enabled: bool = False
    asr_provider: str = "disabled"
    asr_base_url: str = ""
    asr_api_key: str = ""
    asr_model: str = ""
    asr_language: str = "zh"
    asr_timeout_seconds: float = 30.0
    asr_max_retries: int = 1
    asr_max_bytes: int = 2 * 1024 * 1024
    asr_max_seconds: int = 60

    admin_token: str = ""

    difficulty_threshold_score: int = 2
    difficulty_self_too_hard_score: int = 2
    difficulty_incomplete_streak_score: int = 2
    difficulty_help_score: int = 1
    difficulty_incomplete_streak_trigger: int = 2
    difficulty_help_trigger: int = 2

    upload_dir: Path = BASE_DIR / "uploads"
    max_upload_bytes: int = 5 * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
