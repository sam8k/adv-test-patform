from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    app_name: str = "Adversarial Testing Platform"
    debug: bool = False

    # Database
    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/advtest"

    # Redis / Job queue
    redis_url: str = "redis://localhost:6379/0"

    # Object storage (S3-compatible)
    storage_endpoint: Optional[str] = None
    storage_bucket: str = "adv-test-artifacts"
    storage_access_key: str = "minioadmin"
    storage_secret_key: str = "minioadmin"

    # Security
    secret_key: str = "changeme-in-production"
    # if True, allow pickle-based formats (torch .pt/.pth, sklearn .pkl)
    trusted_model_mode: bool = False

    # Worker limits
    default_timeout_seconds: int = 900
    max_memory_mb: int = 8192
    max_gpu_vram_mb: int = 20000
    max_queries: int = 20000

    model_config = {"env_file": ".env"}


settings = Settings()
