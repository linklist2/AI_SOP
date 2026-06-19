"""Pydantic v2 message schemas for REST + WebSocket."""
from __future__ import annotations

import re
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


# ------------------ REST ------------------ #

class VideoInfo(BaseModel):
    id: str
    name: str
    path: str
    size_bytes: int


class UploadResponse(BaseModel):
    id: str
    name: str
    path: str
    size_bytes: int
    duration_sec: Optional[float] = None
    fps: Optional[float] = None


class CreateSessionRequest(BaseModel):
    video_id: str
    video_path: str
    # packing-detection branch fields. ``mode`` defaults to "sop" for
    # back-compat with the main branch; "packing" requires ``recipe_id``.
    mode: Literal["sop", "packing"] = "sop"
    recipe_id: Optional[str] = None


class SessionInfo(BaseModel):
    id: str
    video_id: str
    video_name: str
    status: Literal["idle", "running", "paused", "finished", "error"]
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    progress: int = 0
    total: int = 0


class ConfigPayload(BaseModel):
    yolo_conf: float
    lstm_conf: float
    confirm_frames: int
    target_fps: float
    show_boxes: bool
    show_keypoints: bool
    save_snapshots: bool
    save_log: bool


# ------------------ WebSocket ------------------ #

class Top3Item(BaseModel):
    label: str
    prob: float
    label_cn: str


class StateMessage(BaseModel):
    type: Literal["state"] = "state"
    session_id: str
    t_ms: int
    seq: int
    frame_id: int
    fps: float
    current_pred: str
    expected_show: str
    expected_idx: int
    total: int
    confidence: float
    hit_count: int
    confirm_frames: int
    top3: List[Top3Item] = Field(default_factory=list)
    yolo_conf: float
    lstm_conf: float
    steps: List[dict] = Field(default_factory=list)


class FrameMessage(BaseModel):
    type: Literal["frame"] = "frame"
    session_id: str
    t_ms: int
    seq: int
    w: int
    h: int
    data_b64: str


class StepCompleteMessage(BaseModel):
    type: Literal["step_complete"] = "step_complete"
    session_id: str
    step_idx: int
    show: str
    fine_label: str
    label_cn: str
    confidence: float
    t_sec: float
    done_time_beijing: str
    snapshot_url: Optional[str] = None


class StepStartedMessage(BaseModel):
    type: Literal["step_started"] = "step_started"
    session_id: str
    step_idx: int
    show: str
    fine_label: str
    label_cn: str


class ErrorMessage(BaseModel):
    type: Literal["error"] = "error"
    session_id: str
    code: str
    message: str


class FinishedMessage(BaseModel):
    type: Literal["finished"] = "finished"
    session_id: str
    run_dir: str
    completed: int
    total: int


# Client → server commands

class ClientHello(BaseModel):
    type: Literal["hello"] = "hello"
    client_id: Optional[str] = None


class ClientPause(BaseModel):
    type: Literal["pause"] = "pause"


class ClientResume(BaseModel):
    type: Literal["resume"] = "resume"


class ClientStop(BaseModel):
    type: Literal["stop"] = "stop"


class ClientSetParams(BaseModel):
    type: Literal["set_params"] = "set_params"
    yolo_conf: Optional[float] = None
    lstm_conf: Optional[float] = None
    confirm_frames: Optional[int] = None
    show_boxes: Optional[bool] = None
    show_keypoints: Optional[bool] = None
    save_snapshots: Optional[bool] = None


# =====================================================================
# Packing detection (feat/packing-detection branch)
# =====================================================================

_SAFE_ID = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


# Re-export the canonical RecipeStep / Recipe models from the core layer
# so that the schemas the API layer accepts are the *same class* the
# RecipeStore persists. Avoids the subtle "input is RecipeStep but Pydantic
# rejects it" trap when two parallel definitions exist.
from ..core.recipe import Recipe as _CoreRecipe  # noqa: E402
from ..core.recipe import RecipeStep as _CoreRecipeStep  # noqa: E402


class RecipeStep(_CoreRecipeStep):
    """API-facing alias of the core RecipeStep model."""


class RecipeInfo(_CoreRecipe):
    """API-facing Recipe with derived convenience fields."""
    model_exists: bool = False
    step_count: int = 0


class CreateRecipeRequest(BaseModel):
    model_config = {"protected_namespaces": ()}
    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=256)
    data_yaml: str = Field(..., min_length=1)
    steps: List[RecipeStep]
    model_path: Optional[str] = None

    @field_validator("id")
    @classmethod
    def _check_id(cls, v: str) -> str:
        if not _SAFE_ID.match(v):
            raise ValueError(f"recipe id must match {_SAFE_ID.pattern}; got {v!r}")
        return v


class UpdateRecipeRequest(BaseModel):
    model_config = {"protected_namespaces": ()}
    name: Optional[str] = None
    steps: Optional[List[RecipeStep]] = None
    data_yaml: Optional[str] = None


class RecipeClassesInfo(BaseModel):
    model_config = {"protected_namespaces": ()}
    recipe_id: str
    model_path: str
    model_exists: bool
    classes: List[str]
    yolo_loaded: bool


class TrainRequest(BaseModel):
    model_config = {"protected_namespaces": ()}
    recipe_id: str = Field(..., min_length=1, max_length=64)
    epochs: int = Field(80, ge=1, le=1000)
    imgsz: int = Field(960, ge=64, le=4096)
    batch: int = Field(8, ge=1, le=128)


class TrainJobInfo(BaseModel):
    model_config = {"protected_namespaces": ()}
    id: str
    recipe_id: str
    status: Literal["pending", "running", "finished", "error", "cancelled"]
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    log_tail: str = ""
    epochs: int = 0
    imgsz: int = 0
    batch: int = 0
    error_message: Optional[str] = None
    model_updated: bool = False
