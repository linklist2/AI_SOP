"""Session lifecycle endpoints."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import time
import zipfile
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from ..core.actions import load_actions_for_video
from ..core.config import settings
from ..core.pipeline import InferencePipeline, RuntimeParams
from ..core.session import Session
from ..core.state import SopStateMachine
from ..schemas import (
    CreateSessionRequest,
    FinishedMessage,
    FrameMessage,
    SessionInfo,
    StateMessage,
    StepCompleteMessage,
    StepStartedMessage,
    Top3Item,
)
from ..ws.manager import manager
from ..utils.timeutil import to_beijing_time_str

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _params_default() -> RuntimeParams:
    return RuntimeParams(
        yolo_conf=0.30,
        lstm_conf=0.20,
        confirm_frames=4,
        show_boxes=True,
        show_keypoints=True,
        save_snapshots=True,
        save_log=True,
    )


def _to_info(s: Session) -> SessionInfo:
    return SessionInfo(
        id=s.id,
        video_id=s.video_id,
        video_name=s.video_name,
        status=s.status,
        started_at=s.started_at,
        finished_at=s.finished_at,
        progress=s.progress,
        total=s.total,
    )


@router.post("", response_model=SessionInfo)
async def create_session(req: CreateSessionRequest, request: Request) -> SessionInfo:
    video_path = Path(req.video_path)
    if not video_path.exists():
        raise HTTPException(404, f"video not found: {video_path}")

    mode = req.mode
    recipe = None
    if mode == "packing":
        if not req.recipe_id:
            raise HTTPException(400, "recipe_id is required when mode='packing'")
        from ..core.recipe import recipe_store
        try:
            recipe = recipe_store.require(req.recipe_id)
        except FileNotFoundError as e:
            raise HTTPException(404, str(e))
        total = len(recipe.steps)
    else:
        actions = load_actions_for_video(video_path.name, settings.timeline_csv)
        total = len(actions)

    registry = request.app.state.sessions
    stamp = time.strftime("%Y%m%d_%H%M%S")
    run_dir = settings.runs_dir / f"{video_path.stem}_{stamp}_{int(time.time() * 1000) % 100000}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "snapshots").mkdir(exist_ok=True)
    s = registry.create(
        video_id=req.video_id,
        video_path=video_path,
        run_dir=run_dir,
        total=total,
    )
    s._params = _params_default()  # type: ignore[attr-defined]
    s._mode = mode  # type: ignore[attr-defined]
    s._recipe = recipe  # type: ignore[attr-defined]
    return _to_info(s)


@router.get("", response_model=List[SessionInfo])
async def list_sessions(request: Request) -> List[SessionInfo]:
    registry = request.app.state.sessions
    return [_to_info(s) for s in registry.list()]


@router.get("/{session_id}", response_model=SessionInfo)
async def get_session(session_id: str, request: Request) -> SessionInfo:
    registry = request.app.state.sessions
    s = registry.get(session_id)
    if s is None:
        raise HTTPException(404, "session not found")
    return _to_info(s)


async def _build_pipeline(s: Session, request: Request) -> InferencePipeline:
    bundle = request.app.state.models
    params: RuntimeParams = getattr(s, "_params") or _params_default()
    s._params = params  # type: ignore[attr-defined]
    mode = getattr(s, "_mode", "sop")
    recipe = getattr(s, "_recipe", None)
    yolo_cache = getattr(request.app.state, "yolo_cache", None)
    return InferencePipeline(
        session_id=s.id,
        session=s,  # so the pipeline can publish its state machine handle
        video_path=s.video_path,
        bundle=bundle,
        run_dir=s.run_dir,
        pause_event=s.pause_event,
        stop_event=s.stop_event,
        params=params,
        mode=mode,
        recipe=recipe,
        yolo_cache=yolo_cache,
    )


async def _on_frame(s: Session, msg: FrameMessage) -> None:
    await manager.send(s.id, msg.model_dump())


async def _on_state(s: Session, msg: StateMessage) -> None:
    s.latest_state = msg.model_dump()
    s.progress = msg.expected_idx
    await manager.send(s.id, msg.model_dump())


async def _on_step_complete(s: Session, msg: StepCompleteMessage) -> None:
    await manager.send(s.id, msg.model_dump())


async def _on_step_started(s: Session, msg: StepStartedMessage) -> None:
    await manager.send(s.id, msg.model_dump())


async def _on_finished(s: Session, msg: FinishedMessage) -> None:
    s.status = "finished"
    s.finished_at = time.time()
    await manager.send(s.id, msg.model_dump())


async def _on_error(s: Session, code: str, message: str) -> None:
    s.status = "error"
    await manager.send(s.id, {
        "type": "error", "session_id": s.id,
        "code": code, "message": message,
    })


@router.post("/{session_id}/start", response_model=SessionInfo)
async def start_session(session_id: str, request: Request) -> SessionInfo:
    registry = request.app.state.sessions
    s = registry.get(session_id)
    if s is None:
        raise HTTPException(404, "session not found")
    if s.task is not None and not s.task.done():
        raise HTTPException(409, "session already running")

    # Reset events
    s.pause_event.set()
    s.stop_event.clear()
    s.status = "running"
    s.started_at = time.time()

    pipeline = await _build_pipeline(s, request)

    async def _runner():
        try:
            await pipeline.run(
                on_frame=lambda m: _on_frame(s, m),
                on_state=lambda m: _on_state(s, m),
                on_step_complete=lambda m: _on_step_complete(s, m),
                on_step_started=lambda m: _on_step_started(s, m),
                on_finished=lambda m: _on_finished(s, m),
                on_error=lambda m: _on_error(s, m.code, m.message),
            )
        except Exception as e:
            logger.exception("Pipeline task failed: %s", e)
            s.status = "error"

    s.task = asyncio.create_task(_runner())
    return _to_info(s)


@router.post("/{session_id}/pause", response_model=SessionInfo)
async def pause_session(session_id: str, request: Request) -> SessionInfo:
    registry = request.app.state.sessions
    s = registry.get(session_id)
    if s is None:
        raise HTTPException(404, "session not found")
    s.pause_event.clear()
    s.paused = True
    s.status = "paused"
    return _to_info(s)


@router.post("/{session_id}/resume", response_model=SessionInfo)
async def resume_session(session_id: str, request: Request) -> SessionInfo:
    registry = request.app.state.sessions
    s = registry.get(session_id)
    if s is None:
        raise HTTPException(404, "session not found")
    s.pause_event.set()
    s.paused = False
    s.status = "running"
    return _to_info(s)


@router.post("/{session_id}/stop", response_model=SessionInfo)
async def stop_session(session_id: str, request: Request) -> SessionInfo:
    registry = request.app.state.sessions
    s = registry.get(session_id)
    if s is None:
        raise HTTPException(404, "session not found")
    s.stop_event.set()
    s.pause_event.set()
    if s.task is not None:
        try:
            await asyncio.wait_for(s.task, timeout=2.0)
        except asyncio.TimeoutError:
            s.task.cancel()
    s.status = "finished"
    s.finished_at = time.time()
    return _to_info(s)


@router.post("/{session_id}/skip-step", response_model=SessionInfo)
async def skip_step(session_id: str, request: Request) -> SessionInfo:
    """Force-complete the current expected step without waiting for hits.

    Useful when the model's top-1 prediction has already moved on but the
    state machine is still gating on confirm_frames hits. The pipeline
    notices the bumped expected_idx on its next frame and emits a
    step_complete + step_started pair naturally.
    """
    registry = request.app.state.sessions
    s = registry.get(session_id)
    if s is None:
        raise HTTPException(404, "session not found")
    state = getattr(s, "_state", None)
    if state is None:
        raise HTTPException(409, "pipeline not initialized yet")
    state.request_skip()
    return _to_info(s)


@router.get("/{session_id}/log")
async def download_log(session_id: str, request: Request) -> Response:
    registry = request.app.state.sessions
    s = registry.get(session_id)
    if s is None:
        raise HTTPException(404, "session not found")
    run_dir: Path = s.run_dir
    if not run_dir.exists():
        raise HTTPException(404, "no run output yet")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # events.csv
        events_csv = ""
        if s.latest_state and s.latest_state.get("steps"):
            with io.StringIO() as csvf:
                w = csv.writer(csvf)
                w.writerow(["index", "show", "fine_label", "done", "done_time_sec", "snapshot_path"])
                for step in s.latest_state["steps"]:
                    w.writerow([
                        step.get("index", 0) + 1,
                        step.get("show", ""),
                        step.get("fine_label", ""),
                        step.get("done", False),
                        step.get("done_time_sec", ""),
                        step.get("snapshot_path", "") or "",
                    ])
                events_csv = csvf.getvalue()
        else:
            events_csv = "index,show,fine_label,done,done_time_sec,snapshot_path\n"
        zf.writestr("events.csv", events_csv)

        # result.json
        result = {
            "video": s.video_name,
            "completed": sum(1 for st in (s.latest_state or {}).get("steps", []) if st.get("done")),
            "total": s.total,
            "steps": (s.latest_state or {}).get("steps", []),
            "started_at": s.started_at,
            "finished_at": s.finished_at,
        }
        zf.writestr("result.json", json.dumps(result, ensure_ascii=False, indent=2, default=str))

        # snapshots
        snap_dir = run_dir / "snapshots"
        if snap_dir.exists():
            for p in snap_dir.iterdir():
                if p.suffix.lower() in {".jpg", ".jpeg", ".png"}:
                    zf.write(p, arcname=f"snapshots/{p.name}")

    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="session_{session_id[:8]}.zip"'},
    )


@router.get("/{session_id}/snapshots/{step_idx}")
async def get_snapshot(session_id: str, step_idx: int, request: Request) -> FileResponse:
    registry = request.app.state.sessions
    s = registry.get(session_id)
    if s is None:
        raise HTTPException(404, "session not found")
    snap_dir = s.run_dir / "snapshots"
    if not snap_dir.exists():
        raise HTTPException(404, "no snapshots yet")
    matches = sorted(snap_dir.glob(f"{step_idx + 1:02d}_*.jpg"))
    if not matches:
        raise HTTPException(404, f"no snapshot for step {step_idx}")
    return FileResponse(matches[0], media_type="image/jpeg")
