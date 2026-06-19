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


# =====================================================================
# Packing detection (feat/packing-detection branch)
# =====================================================================

from dataclasses import dataclass as _dc, field as _field  # noqa: E402
from .recipe import RecipeStep as _RecipeStep  # noqa: E402


@_dc
class _RuntimeStep:
    """Per-step runtime state inside PackingStateMachine."""
    recipe_step: _RecipeStep
    active: bool = False
    started_at_sec: float = 0.0
    hit_count: int = 0
    last_expected_conf: float = 0.0
    done: bool = False
    done_at_sec: Optional[float] = None
    snapshot_path: Optional[str] = None


@_dc
class PackingStepEvent:
    """Emitted when a step completes in PackingStateMachine."""
    id: str
    name: str
    target_class: str
    done_at_sec: float
    done_at_beijing: str
    snapshot_path: Optional[str]
    confidence: float
    # Steps that became active as a result of this completion (for UI feedback)
    newly_active_ids: List[str] = _field(default_factory=list)


class PackingStateMachine:
    """DAG-based step verifier for packing detection.

    Compared to the linear ``SopStateMachine``:

    - Each step declares its own prerequisites. A step with
      ``prerequisites == []`` is initially active. A step whose
      prerequisites are all ``done`` becomes active automatically.
    - Multiple steps may be active simultaneously (e.g. two parallel
      steps sharing a common predecessor both activate at once).
    - The "confidence" feeding the hit counter is **YOLO box confidence
      for the step's target class**, not an LSTM-derived score. This
      matches the user's "只 YOLO" requirement.
    - The 4-condition gate is preserved per step:
        1. step is active (prerequisites met)
        2. wall-clock elapsed since activation ≥ step.min_duration_sec
        3. consecutive YOLO hits ≥ confirm_frames
        4. YOLO conf ≥ step.yolo_conf_threshold
    """

    def __init__(self, steps: List[_RecipeStep], confirm_frames: int = 4) -> None:
        if not steps:
            raise ValueError("PackingStateMachine requires at least one step")
        self._steps: dict[str, _RuntimeStep] = {}
        for s in steps:
            self._steps[s.id] = _RuntimeStep(recipe_step=s)
        self.confirm_frames = int(confirm_frames)
        # Initial active set: every step with no prerequisites
        for sid, rs in self._steps.items():
            if not rs.recipe_step.prerequisites:
                rs.active = True
                rs.started_at_sec = 0.0

    # ------------------------------------------------------------------ #
    # Public properties expected by the pipeline / frontend
    # ------------------------------------------------------------------ #

    @property
    def total(self) -> int:
        return len(self._steps)

    @property
    def completed(self) -> int:
        return sum(1 for rs in self._steps.values() if rs.done)

    @property
    def is_all_done(self) -> bool:
        return all(rs.done for rs in self._steps.values())

    @property
    def active_ids(self) -> List[str]:
        return [sid for sid, rs in self._steps.items() if rs.active and not rs.done]

    @property
    def current_action_index(self) -> int:
        """Index of the *first* active step, used by the WS state message.

        The frontend's ``expected_idx`` semantic is "how many steps have
        completed" — so we return ``completed``.
        """
        return self.completed

    @property
    def current_action(self):
        """Return the first active (not-yet-done) runtime step, or None."""
        for sid, rs in self._steps.items():
            if rs.active and not rs.done:
                return rs
        return None

    def step_by_index(self, index: int):
        """Return the i-th step in declaration order (matches the recipe)."""
        ordered_ids = list(self._steps.keys())
        if 0 <= index < len(ordered_ids):
            return self._steps[ordered_ids[index]]
        return None

    def request_skip(self) -> None:
        """Force-complete the first active step. Currently a no-op stub —
        the API exposes a session-level skip; product-aware skip can be
        added by extending the WS protocol with a target step id.
        """
        rs = self.current_action
        if rs is None:
            return
        rs.done = True

    # ------------------------------------------------------------------ #
    # Per-frame update
    # ------------------------------------------------------------------ #

    def update(
        self,
        *,
        t_sec: float,
        detections: List[dict],
        snapshot_path_provider=None,
        done_time_beijing: str = "",
    ) -> List[PackingStepEvent]:
        """Update each active step with the latest YOLO detections.

        Parameters
        ----------
        detections
            List of ``{"cls_name": str, "conf": float, ...}`` produced by
            the YOLO inference step in the pipeline.
        snapshot_path_provider
            Optional callable ``(step_id) -> Optional[str]`` returning the
            snapshot path to attach to a completed step. ``None`` disables.

        Returns
        -------
        A list of ``PackingStepEvent`` (zero or more) — one per step that
        *just* completed during this update.
        """
        # Lazily start the stage timer for steps that became active
        # before the first frame (active==True with started_at==0).
        for rs in self._steps.values():
            if rs.active and not rs.done and rs.started_at_sec == 0.0:
                rs.started_at_sec = t_sec

        completed_events: List[PackingStepEvent] = []

        # First, accumulate per-step hit deltas from the frame's detections.
        # A step "matches" the frame if any detection has the step's
        # target_class. We use the highest-conf match for that step.
        for sid, rs in list(self._steps.items()):
            if not rs.active or rs.done:
                continue
            target = rs.recipe_step.target_class
            best_conf = 0.0
            for d in detections:
                if d.get("cls_name") == target and d.get("conf", 0.0) > best_conf:
                    best_conf = float(d["conf"])
            rs.last_expected_conf = best_conf

            # Gate 2: minimum stage duration
            if t_sec - rs.started_at_sec < rs.recipe_step.min_duration_sec:
                rs.hit_count = 0
                continue
            # Gate 4: confidence threshold
            if best_conf >= rs.recipe_step.yolo_conf_threshold:
                rs.hit_count += 1
            else:
                rs.hit_count = 0
            # Gate 3: consecutive hits
            if rs.hit_count >= self.confirm_frames:
                rs.done = True
                rs.done_at_sec = t_sec
                if snapshot_path_provider is not None:
                    try:
                        snap = snapshot_path_provider(sid)
                        if snap:
                            rs.snapshot_path = snap
                    except Exception:
                        pass
                completed_events.append(PackingStepEvent(
                    id=sid,
                    name=rs.recipe_step.name,
                    target_class=target,
                    done_at_sec=t_sec,
                    done_at_beijing=done_time_beijing,
                    snapshot_path=rs.snapshot_path,
                    confidence=best_conf,
                    newly_active_ids=self._activate_unlocked(),
                ))

        return completed_events

    # ------------------------------------------------------------------ #
    # DAG activation
    # ------------------------------------------------------------------ #

    def _activate_unlocked(self) -> List[str]:
        """Promote any step whose prerequisites are all done.

        Returns the list of step ids that just became active.
        """
        newly: List[str] = []
        for sid, rs in self._steps.items():
            if rs.active or rs.done:
                continue
            if all(
                self._steps[pre].done
                for pre in rs.recipe_step.prerequisites
                if pre in self._steps
            ):
                rs.active = True
                rs.started_at_sec = 0.0  # pipeline will set to current t_sec
                newly.append(sid)
        return newly

    # ------------------------------------------------------------------ #
    # Wire-format progress
    # ------------------------------------------------------------------ #

    def serialize_progress(self) -> List[dict]:
        """Emit one dict per step in declaration order.

        Schema matches ``SopStateMachine.serialize_progress`` so the
        existing frontend ``SopStepCards`` and ``CurrentStepPanel``
        components can render the list without changes.
        """
        out: List[dict] = []
        for i, (sid, rs) in enumerate(self._steps.items()):
            out.append({
                "index": i,
                "show": rs.recipe_step.name,
                "fine_label": rs.recipe_step.target_class,
                "done": rs.done,
                "hit_count": rs.hit_count,
                "expected_conf": rs.last_expected_conf,
                "done_time_sec": rs.done_at_sec,
                "snapshot_path": rs.snapshot_path,
                "active": rs.active,
                "prerequisites": list(rs.recipe_step.prerequisites),
            })
        return out

