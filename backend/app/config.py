"""Application configuration (environment variables with safe defaults)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent


@dataclass
class Settings:
    data_dir: Path = Path(os.getenv("HYDROPLON_DATA_DIR", BACKEND_DIR / "data"))
    frontend_dir: Path = Path(os.getenv("HYDROPLON_FRONTEND_DIR", PROJECT_DIR / "frontend"))
    model_dir: Path = Path(os.getenv("HYDROPLON_MODEL_DIR", BACKEND_DIR / "data" / "model"))
    # overall time budget for one analysis (seconds) – the challenge prefers < 30 s
    analysis_budget_s: float = float(os.getenv("HYDROPLON_BUDGET_S", "24"))
    # optional Open-Meteo commercial key (free tier is used when empty)
    openmeteo_key: str = os.getenv("OPENMETEO_API_KEY", "")
    user_agent: str = "HydroPlon/1.0 (prototype; hackathon KOWR 2026; contact via repository)"
    allowed_origins: list[str] = field(
        default_factory=lambda: [o for o in os.getenv("HYDROPLON_CORS", "").split(",") if o]
    )
    rate_limit_per_min: int = int(os.getenv("HYDROPLON_RATE_LIMIT", "20"))
    max_parcel_area_ha: float = float(os.getenv("HYDROPLON_MAX_AREA_HA", "3000"))


settings = Settings()
