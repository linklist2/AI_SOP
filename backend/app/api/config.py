"""Runtime config GET/PATCH endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..core.config import settings
from ..schemas import ConfigPayload

router = APIRouter(prefix="/api/config", tags=["config"])


_DEFAULTS = {
    "yolo_conf": 0.30,
    "lstm_conf": 0.20,
    "confirm_frames": 4,
    "target_fps": settings.target_fps,
    "show_boxes": True,
    "show_keypoints": True,
    "save_snapshots": True,
    "save_log": True,
}


def _current(request: Request) -> ConfigPayload:
    """Return current defaults (per-session overrides are stored on the session)."""
    return ConfigPayload(**_DEFAULTS)


@router.get("", response_model=ConfigPayload)
async def get_config(request: Request) -> ConfigPayload:
    return _current(request)


@router.patch("", response_model=ConfigPayload)
async def update_config(payload: ConfigPayload, request: Request) -> ConfigPayload:
    _DEFAULTS.update(payload.model_dump())
    return _current(request)
