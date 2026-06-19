"""Application settings loaded from environment variables / .env file."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        protected_namespaces=("settings_",),
    )

    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_dir: Path = BACKEND_ROOT / "models"
    yolo_weights: Path = BACKEND_ROOT / "models" / "yolo" / "weights" / "best.pt"
    yolo_data_yaml: Path = BACKEND_ROOT / "models" / "yolo" / "data.yaml"
    lstm_dir: Path = BACKEND_ROOT / "models" / "lstm"

    timeline_csv: Path = BACKEND_ROOT / "app" / "data" / "full_timeline_10videos_template.csv"
    sample_videos_dir: Path = BACKEND_ROOT / "data" / "sample_videos"
    uploads_dir: Path = BACKEND_ROOT / "storage" / "uploads"
    runs_dir: Path = BACKEND_ROOT / "storage" / "runs"

    # ----- packing-detection (feat/packing-detection branch) -----
    # Per-product recipes, each bound to its own YOLO weights. The legacy
    # `yolo_weights` above is the SOP (5-step) model — packing mode ignores
    # it and uses the recipe's model_path instead.
    recipes_dir: Path = BACKEND_ROOT / "storage" / "recipes"
    train_jobs_dir: Path = BACKEND_ROOT / "storage" / "train_jobs"
    datasets_dir: Path = BACKEND_ROOT / "storage" / "datasets"
    yolo_recipes_dir: Path = BACKEND_ROOT / "models" / "yolo" / "recipes"
    recipe_cache_size: int = 2

    target_fps: float = 15.0
    jpeg_quality: int = 70
    max_frame_width: int = 960

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.app_cors_origins.split(",") if o.strip()]


settings = Settings()
settings.runs_dir.mkdir(parents=True, exist_ok=True)
settings.uploads_dir.mkdir(parents=True, exist_ok=True)
settings.sample_videos_dir.mkdir(parents=True, exist_ok=True)
settings.recipes_dir.mkdir(parents=True, exist_ok=True)
settings.train_jobs_dir.mkdir(parents=True, exist_ok=True)
settings.datasets_dir.mkdir(parents=True, exist_ok=True)
settings.yolo_recipes_dir.mkdir(parents=True, exist_ok=True)
