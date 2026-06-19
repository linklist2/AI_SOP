"""Video list and upload endpoints."""
from __future__ import annotations

import asyncio
import logging
import shutil
import uuid
from pathlib import Path
from typing import List

import cv2
from fastapi import APIRouter, File, HTTPException, UploadFile

from ..core.config import settings
from ..schemas import UploadResponse, VideoInfo

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/videos", tags=["videos"])


def _video_id_for(path: Path) -> str:
    return f"sample::{path.name}" if path.parent == settings.sample_videos_dir else f"upload::{path.stem}"


@router.get("", response_model=List[VideoInfo])
async def list_videos() -> List[VideoInfo]:
    out: List[VideoInfo] = []
    if settings.sample_videos_dir.exists():
        for p in sorted(settings.sample_videos_dir.iterdir()):
            if p.suffix.lower() in {".mp4", ".avi", ".mov", ".mkv", ".wmv"}:
                out.append(VideoInfo(
                    id=_video_id_for(p),
                    name=p.name,
                    path=str(p.resolve()),
                    size_bytes=p.stat().st_size,
                ))
    if settings.uploads_dir.exists():
        for p in sorted(settings.uploads_dir.iterdir()):
            if p.suffix.lower() in {".mp4", ".avi", ".mov", ".mkv", ".wmv"}:
                out.append(VideoInfo(
                    id=_video_id_for(p),
                    name=p.name,
                    path=str(p.resolve()),
                    size_bytes=p.stat().st_size,
                ))
    return out


def _probe_duration_fps(path: Path) -> tuple[float | None, float | None]:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        cap.release()
        return None, None
    fps = cap.get(cv2.CAP_PROP_FPS) or None
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    duration = (frames / fps) if (fps and frames) else None
    cap.release()
    return duration, fps


@router.post("/upload", response_model=UploadResponse)
async def upload_video(file: UploadFile = File(...)) -> UploadResponse:
    if not file.filename:
        raise HTTPException(400, "missing filename")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in {".mp4", ".avi", ".mov", ".mkv", ".wmv"}:
        raise HTTPException(400, f"unsupported video format: {suffix}")
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(file.filename).stem
    safe_stem = "".join(c for c in stem if c.isalnum() or c in "-_") or "video"
    out_path = settings.uploads_dir / f"{safe_stem}_{uuid.uuid4().hex[:8]}{suffix}"
    with out_path.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    duration, fps = await asyncio.to_thread(_probe_duration_fps, out_path)
    return UploadResponse(
        id=_video_id_for(out_path),
        name=out_path.name,
        path=str(out_path.resolve()),
        size_bytes=out_path.stat().st_size,
        duration_sec=duration,
        fps=fps,
    )
