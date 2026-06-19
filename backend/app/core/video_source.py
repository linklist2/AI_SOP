"""Async wrapper around cv2.VideoCapture."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

import cv2
import numpy as np


class VideoSource:
    """Async video frame iterator backed by OpenCV.

    cv2.VideoCapture.read is blocking; we offload it to a default
    executor so the event loop can stay responsive while we wait.
    """

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._cap: Optional[cv2.VideoCapture] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    async def open(self) -> None:
        self._loop = asyncio.get_running_loop()
        # Open on a worker thread to avoid blocking the loop
        cap = await self._loop.run_in_executor(None, cv2.VideoCapture, str(self.path))
        if not cap.isOpened():
            cap.release()
            raise RuntimeError(f"无法打开视频: {self.path}")
        self._cap = cap

    @property
    def fps(self) -> float:
        if self._cap is None:
            return 30.0
        v = self._cap.get(cv2.CAP_PROP_FPS)
        return float(v) if v else 30.0

    @property
    def frame_count(self) -> int:
        if self._cap is None:
            return 0
        return int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    async def read(self) -> Optional[np.ndarray]:
        if self._cap is None or self._loop is None:
            return None
        ok, frame = await self._loop.run_in_executor(None, self._cap.read)
        if not ok:
            return None
        return frame

    async def close(self) -> None:
        if self._cap is not None:
            cap = self._cap
            self._cap = None
            await self._loop.run_in_executor(None, cap.release)
