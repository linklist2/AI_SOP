"""Per-frame feature builder (YOLO detections + MediaPipe hand landmarks).

Lifted verbatim from legacy/ai_sop_gui.py.
"""
from __future__ import annotations

from typing import Dict, List

import numpy as np

from .actions import CLASS_NAMES


def build_feature_row(detections, hands, frame_w: int, frame_h: int) -> np.ndarray:
    det_feat: Dict[str, List[float]] = {k: [0.0, 0.0, 0.0, 0.0, 0.0] for k in CLASS_NAMES}
    for d in detections:
        cls_name = d.get("cls_name")
        if cls_name not in det_feat:
            continue
        conf = float(d.get("conf", 0.0))
        x1, y1, x2, y2 = d.get("xyxy", [0, 0, 0, 0])
        w = max(0.0, float(x2) - float(x1))
        h = max(0.0, float(y2) - float(y1))
        cx = float(x1) + w / 2.0
        cy = float(y1) + h / 2.0

        fw = max(float(frame_w), 1.0)
        fh = max(float(frame_h), 1.0)
        if conf > det_feat[cls_name][0]:
            det_feat[cls_name] = [conf, cx / fw, cy / fh, w / fw, h / fh]

    det_vec: List[float] = []
    for cname in CLASS_NAMES:
        det_vec.extend(det_feat[cname])

    hand_vec = [0.0] * (2 * 21 * 3)
    for hi, hand in enumerate(hands[:2]):
        lms = hand.get("landmarks", [])
        for li, lm in enumerate(lms[:21]):
            base = hi * 63 + li * 3
            hand_vec[base] = float(lm[0]) if len(lm) > 0 else 0.0
            hand_vec[base + 1] = float(lm[1]) if len(lm) > 1 else 0.0
            hand_vec[base + 2] = float(lm[2]) if len(lm) > 2 else 0.0

    return np.array(det_vec + hand_vec, dtype=np.float32)
