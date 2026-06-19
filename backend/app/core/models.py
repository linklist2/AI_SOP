"""Model bundle: LSTM network definition + loader for YOLO/MediaPipe/LSTM.

Decoupled from the PyQt5 worker in legacy/ai_sop_gui.py.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import torch
import torch.nn as nn
from ultralytics import YOLO

logger = logging.getLogger(__name__)


class ActionLSTM(nn.Module):
    def __init__(self, input_size: int, hidden_size: int, num_layers: int, num_classes: int, dropout: float = 0.2):
        super().__init__()
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.fc = nn.Linear(hidden_size, num_classes)

    def forward(self, x):
        out, _ = self.lstm(x)
        return self.fc(out[:, -1, :])


@dataclass
class ModelBundle:
    yolo: YOLO
    lstm: ActionLSTM
    hands: object
    device: str
    id2label: Dict[int, str]
    label2id: Dict[str, int]
    yolo_names: Dict[int, str] = field(default_factory=dict)

    @property
    def num_classes(self) -> int:
        return len(self.id2label)


def _load_mp_hands():
    try:
        import mediapipe as mp
    except Exception as e:
        raise ImportError(
            "请先安装 mediapipe，例如: pip install mediapipe==0.10.14"
        ) from e
    return mp.solutions.hands.Hands(
        static_image_mode=False,
        max_num_hands=2,
        model_complexity=1,
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )


def load_bundle(
    yolo_weights: Path,
    lstm_dir: Path,
    device: Optional[str] = None,
) -> ModelBundle:
    if device is None:
        device = "cuda:0" if torch.cuda.is_available() else "cpu"

    config_path = lstm_dir / "config.json"
    weights_path = lstm_dir / "best_lstm_fine.pt"
    if not config_path.exists():
        raise FileNotFoundError(f"LSTM config.json not found: {config_path}")
    if not weights_path.exists():
        raise FileNotFoundError(f"LSTM weights not found: {weights_path}")
    if not yolo_weights.exists():
        raise FileNotFoundError(f"YOLO weights not found: {yolo_weights}")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    id2label = {int(x["id"]): x["label"] for x in config["label_map"]}
    label2id = {v: k for k, v in id2label.items()}

    lstm = ActionLSTM(
        config["input_size"],
        config["hidden_size"],
        config["num_layers"],
        config["num_classes"],
    ).to(device)
    lstm.load_state_dict(torch.load(weights_path, map_location=device))
    lstm.eval()

    yolo = YOLO(str(yolo_weights))
    hands = _load_mp_hands()

    logger.info("ModelBundle loaded: device=%s, classes=%s", device, list(id2label.values()))
    return ModelBundle(
        yolo=yolo,
        lstm=lstm,
        hands=hands,
        device=device,
        id2label=id2label,
        label2id=label2id,
        yolo_names=dict(yolo.names),
    )
