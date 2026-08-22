from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/city_validator"
    secret_key: str = "dev-only-change-me"
    cors_origins: str = "http://localhost:3000"
    public_api_url: str = "http://localhost:8000"
    image_storage_path: str = "/tmp/city-validator-images"
    storage_mode: str = "local"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_public_url: str = "http://localhost:9000"
    s3_bucket: str = "city-validator-evidence"
    s3_access_key: str = "minio"
    s3_secret_key: str = "minio-dev-password"
    ai_provider: str = "demo"
    vision_webhook_url: str | None = None
    vision_webhook_key: str | None = None
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "gemma3:4b"
    cheap_detector_enabled: bool = True
    redis_url: str = "redis://localhost:6379/0"
    capture_interval_seconds: int = 180
    temporal_min_observations: int = 3
    temporal_window_minutes: int = 20
    consensus_min_votes: int = 3
    consensus_threshold: float = 0.67
    blockchain_mode: str = "local"
    evm_rpc_url: str | None = None
    evm_contract_address: str | None = None
    blockchain_relayer_url: str | None = None
    blockchain_relayer_key: str | None = None
    allow_private_source_urls: bool = False
    allowed_private_source_hosts: str = ""
    simulation_camera_base_url: str | None = None
    demo_mode: bool = True
    onsite_radius_m: float = 150.0
    reporting_mode: str = "demo"
    reporting_endpoint_url: str | None = None
    reporting_api_key: str | None = None
    reward_webhook_url: str | None = None
    reward_webhook_key: str | None = None

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [value.strip() for value in self.cors_origins.split(",") if value.strip()]

    @property
    def allowed_private_source_host_list(self) -> set[str]:
        return {
            value.strip().lower()
            for value in self.allowed_private_source_hosts.split(",")
            if value.strip()
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
