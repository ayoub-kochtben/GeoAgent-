"""Configuration centralisée (variables d'environnement / fichier .env).

Aucun secret n'a de valeur par défaut utilisable en production : `JWT_SECRET`
doit être défini, sinon l'API refuse de démarrer hors mode développement.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # --- Application
    app_env: str = Field(default="development", description="development | test | production")
    api_prefix: str = "/api/v1"
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:4200"]

    # --- Base de données (PostGIS en Docker, SQLite en repli local / tests)
    database_url: str = f"sqlite:///{(REPO_ROOT / 'data' / 'geoagent.db').as_posix()}"

    # --- Sécurité
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = ""
    login_rate_limit_per_minute: int = 10

    # --- Stockage fichiers (hors répertoire public)
    data_dir: Path = REPO_ROOT / "data"

    # --- Limites d'import et de traitement
    max_upload_mb: int = 50
    max_zip_uncompressed_mb: int = 200
    max_zip_members: int = 50
    max_features: int = 50_000
    max_raster_pixels: int = 25_000_000
    analysis_timeout_s: int = 300
    max_concurrent_jobs: int = 2
    jobs_sync: bool = False  # exécute les traitements dans la requête (tests)

    # --- LLM (interface abstraite ; "none" = mode règles, sans LLM)
    llm_provider: str = "ollama"  # ollama | openai_compatible | none
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "qwen2.5:7b"
    llm_api_key: str = ""
    llm_timeout_s: float = 180.0
    # fallback : règles d'abord, LLM seulement si la demande n'est pas reconnue (rapide sur CPU)
    # always   : le LLM planifie toujours (règles en secours)
    llm_planning_mode: str = "fallback"
    llm_explain: bool = False  # reformulation par le LLM (vérifiée) des faits calculés
    llm_temperature: float = 0.0
    agent_max_steps: int = 6

    # --- Sources externes (désactivables ; aucune clé requise pour Earth Search)
    stac_search_url: str = "https://earth-search.aws.element84.com/v1/search"
    stac_collection: str = "sentinel-2-l2a"
    satellite_enabled: bool = True
    geocoder_url: str = "https://nominatim.openstreetmap.org/search"
    geocoder_enabled: bool = True
    external_timeout_s: float = 20.0

    @field_validator("database_url", mode="before")
    @classmethod
    def _default_db(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return f"sqlite:///{(REPO_ROOT / 'data' / 'geoagent.db').as_posix()}"
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip().startswith("["):
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def outputs_dir(self) -> Path:
        return self.data_dir / "outputs"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"

    @property
    def samples_dir(self) -> Path:
        return REPO_ROOT / "data" / "samples"

    def effective_jwt_secret(self) -> str:
        if self.jwt_secret:
            return self.jwt_secret
        if self.app_env == "production":
            raise RuntimeError("JWT_SECRET doit être défini en production.")
        return "dev-only-insecure-secret-change-me"


@lru_cache
def get_settings() -> Settings:
    return Settings()
