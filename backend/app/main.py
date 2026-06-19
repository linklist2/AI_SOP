"""AI-SOP FastAPI application entry point.

Run with:
    uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api import config as config_api
from .api import recipes as recipes_api
from .api import sessions as sessions_api
from .api import train as train_api
from .api import videos as videos_api
from .core.config import settings
from .core.model_cache import YoloModelCache
from .core.models import ModelBundle, load_bundle
from .core.session import SessionRegistry
from .ws import session_router, manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Loading model bundle from %s", settings.model_dir)
    bundle: ModelBundle = load_bundle(
        yolo_weights=settings.yolo_weights,
        lstm_dir=settings.lstm_dir,
    )
    app.state.models = bundle
    app.state.sessions = SessionRegistry()
    # Per-recipe YOLO LRU cache (feat/packing-detection). Even on the
    # main branch this is harmless: it just stays empty unless a session
    # uses mode="packing".
    app.state.yolo_cache = YoloModelCache(max_size=settings.recipe_cache_size)
    logger.info("ModelBundle ready: device=%s, classes=%d",
                bundle.device, bundle.num_classes)
    yield
    # Clean shutdown: stop tracking any in-flight training subprocesses.
    with train_api._processes_lock:
        for _job_id, _proc in list(train_api._processes.items()):
            try:
                if _proc.poll() is None:
                    _proc.terminate()
            except Exception:
                pass
    logger.info("Shutting down")


app = FastAPI(
    title="AI-SOP Backend",
    version="1.0.0",
    description="工业装配 SOP 实时识别后端 (FastAPI + YOLOv8 + MediaPipe + LSTM)",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health():
    models = getattr(app.state, "models", None) if hasattr(app.state, "models") else None
    cache = getattr(app.state, "yolo_cache", None) if hasattr(app.state, "yolo_cache") else None
    return {
        "ok": True,
        "device": getattr(models, "device", None) if models else None,
        "model_dir": str(settings.model_dir),
        "recipe_cache_size": len(cache) if cache else 0,
    }


app.include_router(videos_api.router)
app.include_router(sessions_api.router)
app.include_router(recipes_api.router)
app.include_router(train_api.router)
app.include_router(config_api.router)
app.include_router(session_router)
