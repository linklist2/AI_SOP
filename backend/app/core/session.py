"""Session registry — in-memory map of session_id -> Session.

Sufficient for single-process dev. Production would back this with Redis.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional


@dataclass
class Session:
    id: str
    video_id: str
    video_name: str
    video_path: Path
    run_dir: Path
    status: str = "idle"
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    progress: int = 0
    total: int = 0
    task: Optional[asyncio.Task] = field(default=None, repr=False)
    pause_event: asyncio.Event = field(default_factory=asyncio.Event, repr=False)
    stop_event: asyncio.Event = field(default_factory=asyncio.Event, repr=False)
    latest_state: Optional[dict] = None
    paused: bool = False

    def __post_init__(self):
        # By default the pipeline runs; pause/resume toggle the event.
        self.pause_event.set()


class SessionRegistry:
    def __init__(self):
        self._sessions: Dict[str, Session] = {}
        self._lock = asyncio.Lock()

    def create(self, video_id: str, video_path: Path, run_dir: Path, total: int) -> Session:
        sid = str(uuid.uuid4())
        s = Session(
            id=sid,
            video_id=video_id,
            video_name=video_path.name,
            video_path=video_path,
            run_dir=run_dir,
            total=total,
        )
        self._sessions[sid] = s
        return s

    def get(self, session_id: str) -> Optional[Session]:
        return self._sessions.get(session_id)

    def list(self) -> list[Session]:
        return list(self._sessions.values())

    def remove(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)
