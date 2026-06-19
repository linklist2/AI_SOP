"""Snapshot writer — saves evidence frames to disk."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def save_snapshot(
    frame_bgr: np.ndarray,
    run_dir: Path,
    step_index: int,
    fine_label: str,
    t_sec: float,
) -> str:
    """Save the frame to <run_dir>/snapshots/<NN>_<label>_<t>.jpg; return absolute path."""
    snap_dir = run_dir / "snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{step_index + 1:02d}_{fine_label}_{t_sec:.2f}.jpg".replace("/", "_")
    out = snap_dir / fname
    cv2.imwrite(str(out), frame_bgr)
    return str(out.resolve())
