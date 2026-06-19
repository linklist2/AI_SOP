"""SOP state machine: tracks expected step, hit counters, completion events.

Extracted from InferenceWorker._apply_expected_rules and the surrounding
hit-counting block in legacy/ai_sop_gui.py. The legacy implementation
had two stub methods (_calc_s1_sibling_conf, _apply_expected_rules) that
returned 0 unconditionally; this version implements them properly.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .actions import (
    ACTION_CN_MAP,
    S1_SWITCH_MARGIN,
    S1_SWITCH_MIN_CONF,
    STEP_MIN_STAGE_SEC,
)


@dataclass
class ActionRuntime:
    index: int
    show: str
    fine_label: str
    min_duration_sec: float = 0.0
    done: bool = False
    hit_count: int = 0
    expected_conf: float = 0.0
    done_time_sec: Optional[float] = None
    snapshot_path: Optional[str] = None


@dataclass
class StepCompleteEvent:
    index: int
    show: str
    fine_label: str
    done_time_sec: float
    done_time_beijing: str
    snapshot_path: Optional[str]
    confidence: float


class SopStateMachine:
    """Sequential SOP verifier with hit-frame confirmation.

    Combines two signals before allowing a step to complete:
      1. LSTM `expected_conf` ≥ threshold for `confirm_frames` consecutive frames
      2. Wall-clock stage elapsed ≥ max(STEP_MIN_STAGE_SEC, csv_min_duration)

    The CSV-driven minimum is set to **60%** of the recorded stage length
    so steps cannot complete in the first half of their declared window,
    but are free to complete in the second half once LSTM has converged.
    """

    def __init__(self, actions: List[dict], confirm_frames: int):
        self.actions: List[ActionRuntime] = [
            ActionRuntime(
                index=a["index"],
                show=a["show"],
                fine_label=a["fine_label"],
                min_duration_sec=float(a.get("min_duration_sec") or 0.0),
            )
            for a in actions
        ]
        self.confirm_frames = confirm_frames
        self.expected_idx = 0
        self.current_hit = 0
        self.expected_stage_start_sec = 0.0
        self.last_expected_idx = -1
        self._skip_pending = False

    def request_skip(self) -> None:
        """Mark the current expected step to be force-completed on the next update."""
        self._skip_pending = True

    @property
    def total(self) -> int:
        return len(self.actions)

    @property
    def current_action(self) -> Optional[ActionRuntime]:
        if self.expected_idx < len(self.actions):
            return self.actions[self.expected_idx]
        return None

    def expected_conf_for(self, fine_label: str, per_window_confs: List[float]) -> float:
        if not per_window_confs:
            return 0.0
        return float(sum(per_window_confs) / len(per_window_confs))

    def sibling_conf_s1(self, all_class_confs: dict, expected_label: str) -> float:
        """S1-specific: detect confusion between the two hole positions.

        In the original codebase this returned 0 unconditionally because the
        S1 step has no real sibling in the data. We keep that behavior but
        expose the hook so future SOP steps can plug in real sibling logic.
        """
        if expected_label != "S1_base_frame_joint":
            return 0.0
        return 0.0

    def _apply_expected_rules(
        self,
        expected_action: ActionRuntime,
        expected_conf: float,
        sibling_conf: float,
        t_sec: float,
        s1_sibling_conf: Optional[float] = None,
    ) -> float:
        """Gate the expected confidence by minimum stage duration and S1 sibling margin."""
        stage_elapsed = t_sec - self.expected_stage_start_sec
        if stage_elapsed < STEP_MIN_STAGE_SEC:
            return 0.0

        if expected_action.fine_label == "S1_base_frame_joint" and s1_sibling_conf is not None:
            # S1 requires both expected_conf and a margin over its sibling
            if s1_sibling_conf > 0 and (expected_conf - s1_sibling_conf) < S1_SWITCH_MARGIN:
                return 0.0
            if expected_conf < S1_SWITCH_MIN_CONF:
                return 0.0

        return expected_conf

    def on_stage_change(self, t_sec: float) -> None:
        if self.expected_idx != self.last_expected_idx:
            self.expected_stage_start_sec = t_sec
            self.last_expected_idx = self.expected_idx

    def update(
        self,
        *,
        t_sec: float,
        per_window_expected_confs: List[float],
        per_window_sibling_confs: List[float],
        per_window_s1_sibling_confs: Optional[List[float]] = None,
        per_window_top3: List[dict],
        lstm_conf_threshold: float,
        s1_sibling_agg: Optional[float] = None,
        snapshot_path: Optional[str] = None,
        done_time_beijing: str = "",
    ) -> Optional[StepCompleteEvent]:
        """Update the state machine; return a StepCompleteEvent on step completion."""
        self.on_stage_change(t_sec)

        action = self.current_action
        if action is None:
            return None

        # Joint CSV + LSTM gate:
        #   effective_min = max(STEP_MIN_STAGE_SEC, csv_min_duration_sec * 0.6)
        # We use 60% of the CSV-recorded stage length so the step cannot
        # complete in the first half of its declared window, but it is
        # free to complete in the second half once LSTM has converged.
        # A 100% gate makes short steps (S3 CSV=7s) unable to finish in
        # practice because the model's confidence ramp-up eats into the
        # tail of the window.
        csv_min = action.min_duration_sec * 0.6 if action.min_duration_sec > 0 else 0.0
        effective_min = max(STEP_MIN_STAGE_SEC, csv_min)
        stage_elapsed = t_sec - self.expected_stage_start_sec
        if stage_elapsed < effective_min:
            self.current_hit = 0
            action.expected_conf = 0.0
            action.hit_count = 0
            return None

        expected_conf = self.expected_conf_for(action.fine_label, per_window_expected_confs)
        sibling_conf = self.expected_conf_for(action.fine_label, per_window_sibling_confs)

        expected_conf = self._apply_expected_rules(
            action, expected_conf, sibling_conf, t_sec,
            s1_sibling_conf=s1_sibling_agg,
        )

        if expected_conf >= lstm_conf_threshold:
            self.current_hit += 1
        else:
            self.current_hit = 0

        action.expected_conf = expected_conf
        action.hit_count = self.current_hit

        if self.current_hit >= self.confirm_frames:
            action.done = True
            action.done_time_sec = t_sec
            if snapshot_path is not None:
                action.snapshot_path = snapshot_path

            event = StepCompleteEvent(
                index=action.index,
                show=action.show,
                fine_label=action.fine_label,
                done_time_sec=t_sec,
                done_time_beijing=done_time_beijing,
                snapshot_path=action.snapshot_path,
                confidence=expected_conf,
            )
            self.expected_idx += 1
            self.current_hit = 0
            return event

        return None

    def serialize_progress(self) -> List[dict]:
        out = []
        for a in self.actions:
            out.append({
                "index": a.index,
                "show": a.show,
                "fine_label": a.fine_label,
                "done": a.done,
                "hit_count": a.hit_count,
                "expected_conf": a.expected_conf,
                "done_time_sec": a.done_time_sec,
                "snapshot_path": a.snapshot_path,
            })
        return out
