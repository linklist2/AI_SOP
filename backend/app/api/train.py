"""Training job management (feat/packing-detection).

A training job is a subprocess that runs
``backend.scripts.train_yolo_packing`` for one recipe. Jobs are tracked
via JSON files in ``settings.train_jobs_dir`` so they survive backend
restarts and the user can inspect the log from disk directly.

The job lifecycle is:

    POST /api/train
        → write train_jobs/{job_id}.json (status=pending)
        → spawn BackgroundTasks coroutine that:
            1. status=running
            2. launch subprocess.Popen (stdout/stderr → log file)
            3. wait for exit
            4. status=finished | error
            5. on success: yolo_cache.evict(recipe.model_path)

    GET /api/train/{job_id}
        → returns current state + tail of the log file
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from ..core.config import settings
from ..core.model_cache import YoloModelCache
from ..core.recipe import recipe_store
from ..schemas import TrainJobInfo, TrainRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/train", tags=["train"])

# In-memory index of running subprocesses so we can cancel them.
# (Not persisted across restarts; on restart, orphan jobs are detected
# by checking whether the log file's mtime is too old and the process
# is gone — see ``_is_alive``.)
_processes: Dict[str, subprocess.Popen] = {}
_processes_lock = threading.Lock()


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _job_path(job_id: str) -> Path:
    p = settings.train_jobs_dir / f"{job_id}.json"
    return p


def _log_path(job_id: str) -> Path:
    return settings.train_jobs_dir / f"{job_id}.log"


def _read_job(job_id: str) -> dict:
    p = _job_path(job_id)
    if not p.exists():
        raise HTTPException(404, f"train job not found: {job_id}")
    return json.loads(p.read_text(encoding="utf-8"))


def _write_job(data: dict) -> None:
    p = _job_path(data["id"])
    p.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _read_log_tail(job_id: str, max_bytes: int = 4096) -> str:
    p = _log_path(job_id)
    if not p.exists():
        return ""
    try:
        size = p.stat().st_size
        with p.open("rb") as f:
            if size > max_bytes:
                f.seek(size - max_bytes)
            data = f.read()
        # Replace non-utf8 bytes defensively
        return data.decode("utf-8", errors="replace")
    except Exception:
        return ""


def _job_to_info(d: dict) -> TrainJobInfo:
    return TrainJobInfo(
        id=d["id"],
        recipe_id=d["recipe_id"],
        status=d["status"],
        started_at=d.get("started_at"),
        finished_at=d.get("finished_at"),
        log_tail=_read_log_tail(d["id"]),
        epochs=int(d.get("epochs", 0)),
        imgsz=int(d.get("imgsz", 0)),
        batch=int(d.get("batch", 0)),
        error_message=d.get("error_message"),
        model_updated=bool(d.get("model_updated", False)),
    )


@router.get("", response_model=List[TrainJobInfo])
async def list_jobs(recipe_id: Optional[str] = None) -> List[TrainJobInfo]:
    out: List[TrainJobInfo] = []
    for p in sorted(settings.train_jobs_dir.glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if recipe_id is not None and d.get("recipe_id") != recipe_id:
            continue
        out.append(_job_to_info(d))
    return out


@router.post("", response_model=TrainJobInfo, status_code=201)
async def start_train(
    req: TrainRequest,
    request: Request,
    bg: BackgroundTasks,
) -> TrainJobInfo:
    try:
        recipe = recipe_store.require(req.recipe_id)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))

    job_id = uuid.uuid4().hex[:12]
    now = _now_iso()
    data = {
        "id": job_id,
        "recipe_id": recipe.id,
        "status": "pending",
        "started_at": None,
        "finished_at": None,
        "epochs": req.epochs,
        "imgsz": req.imgsz,
        "batch": req.batch,
        "model_path": recipe.model_path,
        "data_yaml": recipe.data_yaml,
        "log_path": str(_log_path(job_id)),
        "error_message": None,
        "model_updated": False,
    }
    _write_job(data)
    # Schedule the actual run.
    bg.add_task(_run_training_job, job_id, data, request.app.state.yolo_cache)
    return _job_to_info(data)


@router.get("/{job_id}", response_model=TrainJobInfo)
async def get_job(job_id: str) -> TrainJobInfo:
    d = _read_job(job_id)
    # If the process was killed externally (e.g. backend restart), the
    # job might still say "running" but the subprocess is gone. Try to
    # reconcile.
    if d["status"] in ("pending", "running"):
        with _processes_lock:
            proc = _processes.get(job_id)
        if proc is None or proc.poll() is not None:
            # Process not tracked or already exited; assume finished
            if d["status"] == "running" and proc is not None and proc.returncode != 0:
                d["status"] = "error"
                d["error_message"] = (d.get("error_message") or "") + "\n[reconciler] process exited non-zero"
                d["finished_at"] = d.get("finished_at") or _now_iso()
                _write_job(d)
    return _job_to_info(d)


@router.post("/{job_id}/cancel", response_model=TrainJobInfo)
async def cancel_job(job_id: str) -> TrainJobInfo:
    d = _read_job(job_id)
    if d["status"] not in ("pending", "running"):
        raise HTTPException(409, f"job is {d['status']}, cannot cancel")
    with _processes_lock:
        proc = _processes.get(job_id)
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except Exception:
            pass
    d["status"] = "cancelled"
    d["finished_at"] = _now_iso()
    _write_job(d)
    return _job_to_info(d)


# --------------------------------------------------------------------------- #
# Background task body
# --------------------------------------------------------------------------- #

def _run_training_job(job_id: str, data: dict, yolo_cache: Optional[YoloModelCache]) -> None:
    """Execute a training job in a subprocess and update job state."""
    log_path = Path(data["log_path"])
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # Build the command. We invoke the same Python interpreter that's
    # running uvicorn, with the training script as a module.
    cmd = [
        sys.executable, "-u",
        "-m", "backend.scripts.train_yolo_packing",
        "--recipe-id", data["recipe_id"],
        "--data", data["data_yaml"],
        "--model", "yolov8s.pt",
        "--epochs", str(data["epochs"]),
        "--imgsz", str(data["imgsz"]),
        "--batch", str(data["batch"]),
        "--name", data["recipe_id"],
    ]
    logger.info("train job %s starting: %s", job_id, " ".join(cmd))

    data["status"] = "running"
    data["started_at"] = _now_iso()
    _write_job(data)

    # The Popen is registered BEFORE we wait on it so /cancel can find it.
    proc = None
    try:
        with log_path.open("wb") as logf:
            proc = subprocess.Popen(
                cmd,
                stdout=logf,
                stderr=subprocess.STDOUT,
                cwd=str(settings.runs_dir.parent),  # backend root
                env={**os.environ, "PYTHONUNBUFFERED": "1"},
            )
        with _processes_lock:
            _processes[job_id] = proc
        rc = proc.wait()
        if data["status"] == "cancelled":
            # Already updated by /cancel — leave as is.
            return
        if rc == 0:
            data["status"] = "finished"
            data["model_updated"] = True
            # Invalidate any cached YOLO so the next session re-loads
            # the freshly-trained weights.
            if yolo_cache is not None and data.get("model_path"):
                yolo_cache.evict(Path(data["model_path"]))
        else:
            data["status"] = "error"
            data["error_message"] = f"exit code {rc}"
    except Exception as e:
        logger.exception("train job %s failed", job_id)
        data["status"] = "error"
        data["error_message"] = str(e)
    finally:
        data["finished_at"] = _now_iso()
        _write_job(data)
        with _processes_lock:
            _processes.pop(job_id, None)
