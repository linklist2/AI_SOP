"""Image utilities — encode BGR frames to base64 JPEG for the WS stream."""
from __future__ import annotations

import base64
from typing import Tuple

import cv2
import numpy as np


def resize_keep_ratio(frame: np.ndarray, max_width: int) -> np.ndarray:
    h, w = frame.shape[:2]
    if w <= max_width:
        return frame
    scale = max_width / w
    return cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)


def bgr_to_jpeg_b64(frame: np.ndarray, quality: int = 70, max_width: int = 960) -> Tuple[str, int, int]:
    """Encode BGR frame to base64 JPEG; return (b64_string, w, h)."""
    resized = resize_keep_ratio(frame, max_width) if max_width else frame
    ok, buf = cv2.imencode(".jpg", resized, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        return "", resized.shape[1], resized.shape[0]
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")
    return b64, resized.shape[1], resized.shape[0]
