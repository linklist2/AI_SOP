"""AI-SOP FastAPI application entry point.

Run with:
    uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api import config as config_api
from .api import sessions as sessions_api
from .api import videos as videos_api
from .core.config import settings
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
    logger.info("ModelBundle ready: device=%s, classes=%d",
                bundle.device, bundle.num_classes)
    yield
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
    return {
        "ok": True,
        "device": getattr(app.state.models, "device", None) if hasattr(app.state, "models") else None,
        "model_dir": str(settings.model_dir),
    }


app.include_router(videos_api.router)
app.include_router(sessions_api.router)
app.include_router(config_api.router)
app.include_router(session_router)
