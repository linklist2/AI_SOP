"""Pydantic v2 message schemas for REST + WebSocket."""
from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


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
