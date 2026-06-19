"""Action / SOP step definitions and CSV loader.

All constants and lookup tables that used to live as module-level
globals in legacy/ai_sop_gui.py are gathered here.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

import pandas as pd

CLASS_NAMES = ["base", "frame", "mirror", "screw"]
SOURCE_WINDOWS = [48, 72, 96]
S1_SWITCH_MARGIN = 0.05
S1_SWITCH_MIN_CONF = 0.40
CONFIRM_FRAMES_FIXED = 8
YOLO_BOX_THICKNESS = 3
YOLO_TEXT_SIZE = 38
YOLO_TEXT_OFFSET_Y = 36
HAND_LANDMARK_THICKNESS = 4
HAND_CONNECTION_THICKNESS = 4
HAND_CIRCLE_RADIUS = 5
STEP_MIN_STAGE_SEC = 2.0

DEFAULT_ACTION_DEFS: List[Tuple[str, str]] = [
    ("第一步：安装底座与骨架连接处", "S1_base_frame_joint"),
    ("第二步：固定骨架与镜面", "S2_frame_mirror_fix"),
    ("第三步：安装右边螺丝", "S3_right_screw"),
    ("第四步：安装左边螺丝", "S4_left_screw"),
    ("第五步：安装完成检查", "S5_final_check"),
]

ACTION_CN_MAP = {
    "S1_base_frame_joint": "安装底座与骨架连接处",
    "S2_frame_mirror_fix": "固定骨架与镜面",
    "S3_right_screw": "安装右边螺丝",
    "S4_left_screw": "安装左边螺丝",
    "S5_final_check": "安装完成检查",
    "background": "背景",
}

YOLO_CN_MAP = {
    "base": "底座",
    "frame": "骨架",
    "mirror": "镜面",
    "screw": "螺丝",
}


def fine_label_from_row(step_id) -> str:
    s = str(step_id)
    return {
        "S1": "S1_base_frame_joint",
        "S2": "S2_frame_mirror_fix",
        "S3": "S3_right_screw",
        "S4": "S4_left_screw",
        "S5": "S5_final_check",
    }.get(s, "background")


def action_to_cn(label: str) -> str:
    return ACTION_CN_MAP.get(label, label)


def load_actions_for_video(
    video_name: str,
    timeline_csv: Optional[Path] = None,
) -> List[dict]:
    """Return a list of {index, show, fine_label, min_duration_sec} dicts.

    Reads the timeline CSV if it exists; otherwise falls back to the
    built-in DEFAULT_ACTION_DEFS. Each action carries its expected
    duration (end_sec - start_sec from CSV) so the state machine can
    enforce a real-time gate per stage.
    """
    actions: List[dict] = []
    if timeline_csv is not None and timeline_csv.exists():
        try:
            df = pd.read_csv(timeline_csv)
            sdf = df[df["video_name"] == video_name].copy().sort_values(["start_sec", "end_sec"])
            if not sdf.empty:
                for i, r in sdf.reset_index(drop=True).iterrows():
                    fine = fine_label_from_row(r["step_id"])
                    show_cn = ACTION_CN_MAP.get(fine, fine)
                    show = f"第{i + 1}步：{show_cn}"
                    duration = max(0.0, float(r["end_sec"]) - float(r["start_sec"]))
                    actions.append({
                        "index": i,
                        "show": show,
                        "fine_label": fine,
                        "min_duration_sec": duration,
                    })
        except Exception:
            actions = []

    if not actions:
        for i, (show, fine) in enumerate(DEFAULT_ACTION_DEFS):
            actions.append({"index": i, "show": show, "fine_label": fine, "min_duration_sec": 0.0})
    return actions
