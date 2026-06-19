"""OpenCV-only drawing of YOLO bounding boxes with Chinese labels.

This replaces the legacy draw_yolo_boxes_cn that depended on PIL.ImageFont
loading Windows .ttc files. We instead cache the Chinese label image (a
PIL-rendered bitmap) once, then stamp it onto frames with OpenCV.
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

from ..core.actions import YOLO_CN_MAP


def _candidate_font_paths() -> list[str]:
    return [
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simsun.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    ]


@lru_cache(maxsize=1)
def _load_font(font_size: int = 38):
    from PIL import ImageFont
    for fp in _candidate_font_paths():
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, font_size)
            except Exception:
                continue
    return ImageFont.load_default()


@lru_cache(maxsize=512)
def _label_bitmap(text: str, font_size: int) -> Optional[Tuple[np.ndarray, int, int]]:
    """Pre-render Chinese label into an RGBA numpy array for fast OpenCV stamping."""
    from PIL import Image, ImageDraw
    font = _load_font(font_size)
    # Measure with a temporary draw
    tmp = Image.new("RGBA", (1, 1))
    td = ImageDraw.Draw(tmp)
    try:
        l, t, r, b = td.textbbox((0, 0), text, font=font)
        tw, th = r - l, b - t
    except Exception:
        tw, th = td.textsize(text, font=font)
    if tw <= 0 or th <= 0:
        return None
    img = Image.new("RGBA", (tw + 8, th + 8), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    dr.text((4 - l, 4 - t), text, fill=(60, 220, 120, 255), font=font)
    arr = np.array(img)
    return arr, tw + 8, th + 8


def draw_yolo_boxes_cn(
    frame: np.ndarray,
    boxes,
    names_map: Dict[int, str],
    cn_map: Optional[Dict[str, str]] = None,
    box_thickness: int = 3,
    font_size: int = 38,
    text_offset_y: int = 36,
) -> np.ndarray:
    """Draw YOLO boxes + Chinese labels on a BGR frame, returning a new frame."""
    if boxes is None or len(boxes) == 0:
        return frame
    vis = frame.copy()
    cn_lookup = cn_map or YOLO_CN_MAP
    for box in boxes:
        try:
            cls_id = int(box.cls[0])
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
        except Exception:
            continue
        cls_name = names_map.get(cls_id, str(cls_id))
        cls_cn = cn_lookup.get(cls_name, cls_name)
        cv2.rectangle(vis, (x1, y1), (x2, y2), (60, 220, 120), box_thickness)
        bm = _label_bitmap(cls_cn, font_size)
        if bm is not None:
            arr, tw, th = bm
            ty = max(2, y1 - text_offset_y)
            tx = x1
            if 0 <= tx < vis.shape[1] - tw and 0 <= ty < vis.shape[0] - th:
                # Stamp RGBA bitmap onto BGR frame using alpha blending
                bgr = vis[ty:ty + th, tx:tx + tw]
                alpha = arr[:, :, 3:4].astype(np.float32) / 255.0
                rgb = arr[:, :, :3][:, :, ::-1]  # RGBA -> BGR
                blended = (rgb.astype(np.float32) * alpha + bgr.astype(np.float32) * (1 - alpha))
                vis[ty:ty + th, tx:tx + tw] = blended.astype(np.uint8)
    return vis
