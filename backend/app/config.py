from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


_project_root = Path(__file__).resolve().parent.parent.parent
_backend_dir = Path(__file__).resolve().parent.parent
_default_db_file = (_project_root / "data" / "infrasense.db").resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(
            str(_project_root / ".env"),
            str(_backend_dir / ".env"),
            "../.env",
            ".env",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "InfraSense AI"
    database_url: str = f"sqlite:///{_default_db_file.as_posix()}"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    energy_atlas_base_url: str = "https://api.energymap.in"
    energy_atlas_api_key: str = ""
    energy_atlas_timeout_seconds: float = 20.0

    overpass_url: str = "https://overpass-api.de/api/interpreter"
    overpass_fallback_urls: str = (
        "https://overpass.openstreetmap.fr/api/interpreter,"
        "https://overpass.kumi.systems/api/interpreter"
    )
    overpass_timeout_seconds: float = 25.0
    overpass_default_radius_m: int = 15000
    overpass_max_response_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    overpass_max_way_vertices: int = Field(default=2000, ge=10, le=50000)
    grid_asset_search_radius_km: float = Field(default=25.0, ge=1, le=100)
    grid_asset_max_geometry_bytes: int = Field(default=1024 * 1024, ge=1024, le=20 * 1024 * 1024)
    grid_asset_max_geometry_vertices: int = Field(default=5000, ge=10, le=50000)
    land_suitability_road_radius_m: int = 5000
    report_osm_evidence_limit: int = Field(default=50, ge=0, le=500)
    report_osm_page_limit: int = Field(default=100, ge=1, le=500)
    report_pdf_osm_appendix_limit: int = Field(default=20, ge=0, le=100)
    http_user_agent: str = "InfraSenseAI/0.1 (local academic prototype)"

    @property
    def cors_origin_list(self) -> list[str]:
        return [part.strip() for part in self.cors_origins.split(",") if part.strip()]

    @property
    def overpass_endpoints(self) -> list[str]:
        endpoints: list[str] = []
        if self.overpass_url and self.overpass_url.strip():
            endpoints.append(self.overpass_url.strip())
        for raw in self.overpass_fallback_urls.split(","):
            cleaned = raw.strip()
            if cleaned and cleaned not in endpoints:
                endpoints.append(cleaned)
        return endpoints or ["https://overpass-api.de/api/interpreter"]

    @property
    def energy_atlas_configured(self) -> bool:
        return bool(self.energy_atlas_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
