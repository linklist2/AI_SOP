"""Multi-scale LSTM voting + pred_history smoothing.

Lifted from legacy/ai_sop_gui.py::InferenceWorker.run (steps 9-11) and
isolated into a pure function so the async pipeline can call it each
frame.
"""
from __future__ import annotations

from collections import deque
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch

from .actions import SOURCE_WINDOWS, action_to_cn
from .models import ModelBundle


def multi_scale_vote(
    feat_arr: np.ndarray,
    bundle: ModelBundle,
    pred_history: deque,
    expected_label: Optional[str] = None,
    windows: Optional[List[int]] = None,
) -> Tuple[str, float, List[Tuple[str, float, str]], str, List[float]]:
    """Run LSTM on multiple temporal windows and return a fused prediction.

    Returns
    -------
    current_pred        : str     — smoothed top-1 label (over pred_history)
    expected_conf       : float   — mean softmax prob of `expected_label`
                                    across scales (0.0 if unknown / not seen)
    top3                : list of (label, prob, label_cn) tuples
    top3_text           : str     — "中文:0.87 | ..." for legacy compat
    full_class_probs    : list[float] — mean softmax over all action classes
                                    (length = len(id2label), background included)
    """
    if windows is None:
        windows = SOURCE_WINDOWS

    per_scale_probs: List[np.ndarray] = []
    scale_preds: List[str] = []
    agg: Dict[str, float] = {}

    for src_len in windows:
        if len(feat_arr) < src_len:
            continue

        src_seq = feat_arr[-src_len:]
        pos = np.linspace(0, src_len - 1, 48)
        idx = np.clip(np.round(pos).astype(int), 0, src_len - 1)
        seq = src_seq[idx]

        xb = torch.from_numpy(seq[None, ...]).float().to(bundle.device)
        with torch.no_grad():
            logits = bundle.lstm(xb)
            probs = torch.softmax(logits, dim=1)

        probs_np = probs[0].detach().cpu().numpy()
        per_scale_probs.append(probs_np)

        for i_cls, p_cls in enumerate(probs_np):
            lb = bundle.id2label.get(i_cls, "")
            if lb and lb != "background":
                agg[lb] = max(agg.get(lb, 0.0), float(p_cls))

        pid = int(torch.argmax(probs, dim=1).item())
        scale_preds.append(bundle.id2label.get(pid, "background"))

    if not per_scale_probs:
        return "background", 0.0, [], "-", []

    top3_sorted = sorted(agg.items(), key=lambda x: x[1], reverse=True)[:3]
    top3 = [(lb, p, action_to_cn(lb)) for lb, p in top3_sorted]
    top3_text = " | ".join([f"{cn}:{p:.2f}" for lb, p, cn in top3])

    votes: Dict[str, int] = {}
    for p in scale_preds:
        votes[p] = votes.get(p, 0) + 1
    current_pred = max(votes, key=votes.get)

    pred_history.append(current_pred)
    smooth_votes: Dict[str, int] = {}
    for p in pred_history:
        smooth_votes[p] = smooth_votes.get(p, 0) + 1
    current_pred = max(smooth_votes, key=smooth_votes.get)

    mean_probs = np.mean(np.stack(per_scale_probs, axis=0), axis=0)
    full_class_probs = [float(p) for p in mean_probs.tolist()]

    expected_conf = 0.0
    if expected_label:
        expected_class_id = bundle.label2id.get(expected_label)
        if expected_class_id is not None and 0 <= expected_class_id < len(mean_probs):
            expected_conf = float(mean_probs[expected_class_id])

    return (
        current_pred,
        expected_conf,
        top3,
        top3_text,
        full_class_probs,
    )




def aggregate_top3(per_window_top3: List[Dict[str, float]]) -> List[Tuple[str, float, str]]:
    """Merge per-window top3 dicts into a single sorted list of (label, prob, label_cn)."""
    agg: Dict[str, float] = {}
    for d in per_window_top3:
        for lb, p in d.items():
            if lb == "background":
                continue
            agg[lb] = max(agg.get(lb, 0.0), p)
    sorted_items = sorted(agg.items(), key=lambda x: x[1], reverse=True)[:3]
    return [(lb, p, action_to_cn(lb)) for lb, p in sorted_items]

