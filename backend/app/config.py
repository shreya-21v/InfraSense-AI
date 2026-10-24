from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "InfraSense AI"
    database_url: str = "sqlite:///./../data/infrasense.db"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    energy_atlas_base_url: str = "https://api.energymap.in"
    energy_atlas_api_key: str = ""
    energy_atlas_timeout_seconds: float = 20.0

    overpass_url: str = "https://overpass-api.de/api/interpreter"
    overpass_timeout_seconds: float = 30.0
    overpass_default_radius_m: int = 15000
    http_user_agent: str = "InfraSenseAI/0.1 (local academic prototype)"

    @property
    def cors_origin_list(self) -> list[str]:
        return [part.strip() for part in self.cors_origins.split(",") if part.strip()]

    @property
    def energy_atlas_configured(self) -> bool:
        return bool(self.energy_atlas_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
