"""Central settings for KrishiMitra.

All values come from environment variables (or a .env file) and fall back to
safe defaults, so the app runs with zero configuration.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Project root = folder that contains the "app" package
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _str(name: str, default: str) -> str:
    return os.getenv(name, default).strip()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _path(name: str, default: str) -> Path:
    """Relative paths are resolved from the project root."""
    p = Path(_str(name, default))
    return p if p.is_absolute() else BASE_DIR / p


@dataclass(frozen=True)
class Settings:
    app_name: str = _str("APP_NAME", "KrishiMitra")
    version: str = "1.0.0"
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in _str("CORS_ORIGINS", "*").split(",") if o.strip()]
    )

    # Storage
    database_path: Path = _path("DATABASE_PATH", "data/krishimitra.db")
    upload_dir: Path = _path("UPLOAD_DIR", "data/uploads")
    max_upload_mb: int = _int("MAX_UPLOAD_MB", 8)

    # Model
    model_path: Path = _path("MODEL_PATH", "models/krishimitra_mobilenetv2.keras")
    tflite_model_path: Path = _path("TFLITE_MODEL_PATH", "models/krishimitra_mobilenetv2.tflite")
    class_names_path: Path = _path("CLASS_NAMES_PATH", "models/class_names.json")
    img_size: int = _int("IMG_SIZE", 224)
    force_demo_mode: bool = _bool("FORCE_DEMO_MODE", False)
    low_confidence_threshold: float = _float("LOW_CONFIDENCE_THRESHOLD", 0.55)

    # Weather
    open_meteo_url: str = _str("OPEN_METEO_URL", "https://api.open-meteo.com/v1/forecast")
    open_meteo_geocode_url: str = _str(
        "OPEN_METEO_GEOCODE_URL", "https://geocoding-api.open-meteo.com/v1/search"
    )
    weather_timeout: int = _int("WEATHER_TIMEOUT_SECONDS", 10)
    weather_cache_minutes: int = _int("WEATHER_CACHE_MINUTES", 60)
    default_lat: float = _float("DEFAULT_LAT", 11.0168)
    default_lon: float = _float("DEFAULT_LON", 76.9558)
    default_place: str = _str("DEFAULT_PLACE", "Coimbatore")

    # Cost assumptions (rupees)
    price_urea_per_kg: float = _float("PRICE_UREA_PER_KG", 5.92)
    price_dap_per_kg: float = _float("PRICE_DAP_PER_KG", 27.0)
    price_mop_per_kg: float = _float("PRICE_MOP_PER_KG", 34.0)
    pump_flow_lph: float = _float("PUMP_FLOW_LPH", 15000)
    pump_cost_per_hour: float = _float("PUMP_COST_PER_HOUR", 60)

    # Fixed paths
    data_dir: Path = BASE_DIR / "app" / "data"
    frontend_dir: Path = BASE_DIR / "frontend"


settings = Settings()
