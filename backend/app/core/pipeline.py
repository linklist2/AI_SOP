"""Async inference pipeline.

Refactor of legacy/ai_sop_gui.py::InferenceWorker.run. The PyQt signals
become async callbacks; QThread is replaced by asyncio.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Awaitable, Callable, List, Optional, Tuple

import cv2
import numpy as np
import torch

from .actions import (
    CONFIRM_FRAMES_FIXED,
    SOURCE_WINDOWS,
    load_actions_for_video,
)
from .config import settings
from .features import build_feature_row
from .fusion import multi_scale_vote
from .models import ModelBundle
from .state import SopStateMachine
from .video_source import VideoSource
from ..schemas import (
    ErrorMessage,
    FinishedMessage,
    FrameMessage,
    StateMessage,
    StepCompleteMessage,
    StepStartedMessage,
    Top3Item,
)
from ..utils.draw import draw_yolo_boxes_cn
from ..utils.image import bgr_to_jpeg_b64
from ..utils.snapshot import save_snapshot
from ..utils.timeutil import to_beijing_time_str

logger = logging.getLogger(__name__)


OnFrame = Callable[[FrameMessage], Awaitable[None]]
OnState = Callable[[StateMessage], Awaitable[None]]
OnStepComplete = Callable[[StepCompleteMessage], Awaitable[None]]
OnStepStarted = Callable[[StepStartedMessage], Awaitable[None]]
OnFinished = Callable[[FinishedMessage], Awaitable[None]]
OnError = Callable[[ErrorMessage], Awaitable[None]]


class RuntimeParams:
    """Runtime knobs; mirrors the legacy RuntimeParams dataclass."""

    def __init__(
        self,
        yolo_conf: float = 0.30,
        lstm_conf: float = 0.50,
        confirm_frames: int = CONFIRM_FRAMES_FIXED,
        show_boxes: bool = True,
        show_keypoints: bool = True,
        save_snapshots: bool = True,
        save_log: bool = True,
    ):
        self.yolo_conf = yolo_conf
        self.lstm_conf = lstm_conf
        self.confirm_frames = confirm_frames
        self.show_boxes = show_boxes
        self.show_keypoints = show_keypoints
        self.save_snapshots = save_snapshots
        self.save_log = save_log

    def update(
        self,
        yolo_conf: Optional[float] = None,
        lstm_conf: Optional[float] = None,
        confirm_frames: Optional[int] = None,
        show_boxes: Optional[bool] = None,
        show_keypoints: Optional[bool] = None,
        save_snapshots: Optional[bool] = None,
    ):
        if yolo_conf is not None:
            self.yolo_conf = float(yolo_conf)
        if lstm_conf is not None:
            self.lstm_conf = float(lstm_conf)
        if confirm_frames is not None:
            self.confirm_frames = int(confirm_frames)
        if show_boxes is not None:
            self.show_boxes = bool(show_boxes)
        if show_keypoints is not None:
            self.show_keypoints = bool(show_keypoints)
        if save_snapshots is not None:
            self.save_snapshots = bool(save_snapshots)


class InferencePipeline:
    """Per-session async inference loop.

    Constructed for a single video file, then `.run()` is called as
    an asyncio task. Pause/resume/stop are coordinated via
    asyncio.Event objects owned by the parent Session.

    Two modes:
      - "sop" (default): original 5-step pipeline. YOLO + MediaPipe +
        LSTM + SopStateMachine. ``bundle.yolo`` is used.
      - "packing" (feat/packing-detection): YOLO only, no LSTM/MediaPipe.
        Uses ``recipe.model_path`` via the shared ``YoloModelCache`` and
        ``PackingStateMachine`` for DAG-based step completion.
    """

    def __init__(
        self,
        session_id: str,
        video_path: Path,
        bundle: ModelBundle,
        run_dir: Path,
        pause_event: asyncio.Event,
        stop_event: asyncio.Event,
        params: Optional[RuntimeParams] = None,
        session: Optional[object] = None,
        mode: str = "sop",
        recipe: Optional[object] = None,
        yolo_cache: Optional[object] = None,
    ):
        self.session_id = session_id
        self.video_path = Path(video_path)
        self.bundle = bundle
        self.run_dir = Path(run_dir)
        self.pause_event = pause_event
        self.stop_event = stop_event
        self.params = params or RuntimeParams()
        self._session_ref = session  # back-reference for publishing state handle
        self.mode = mode
        self.recipe = recipe
        # YoloModelCache is owned by app.state; in tests pass a mock.
        self._yolo_cache = yolo_cache

        self._loop = asyncio.get_event_loop()
        self._source = VideoSource(self.video_path)
        self._state: Optional[SopStateMachine] = None
        # PackingStateMachine only used in mode=="packing". Set up lazily
        # inside ``run()`` because it needs the recipe steps to be available.
        self._packing_state = None
        self._seq = 0
        self._last_emit_t_ms = -1.0
        self._target_fps = float(settings.target_fps)
        # Two dedicated executors so YOLO and MediaPipe can run in parallel
        # instead of queueing on the default ThreadPoolExecutor.
        self._yolo_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="yolo")
        self._mp_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mediapipe")
        # Wall-clock origin for the *stage gate*. We anchor it the moment
        # we transition into step 0 so all subsequent step durations are
        # measured in real elapsed time, not "frame_id / fps" which is
        # sensitive to read jitter and pause/resume cycles.
        self._wall_origin = 0.0
        self._last_pause_offset = 0.0

    # ------------- async entry point ------------- #

    async def run(
        self,
        on_frame: OnFrame,
        on_state: OnState,
        on_step_complete: OnStepComplete,
        on_step_started: OnStepStarted,
        on_finished: OnFinished,
        on_error: OnError,
    ) -> None:
        # Dispatch by mode. Both branches share the per-frame loop body
        # but use different YOLO backends (cache vs. bundle) and
        # different state machines.
        if self.mode == "packing":
            await self._run_packing(
                on_frame, on_state, on_step_complete, on_step_started,
                on_finished, on_error,
            )
        else:
            await self._run_sop(
                on_frame, on_state, on_step_complete, on_step_started,
                on_finished, on_error,
            )

    async def _run_sop(
        self,
        on_frame: OnFrame,
        on_state: OnState,
        on_step_complete: OnStepComplete,
        on_step_started: OnStepStarted,
        on_finished: OnFinished,
        on_error: OnError,
    ) -> None:
        try:
            actions = load_actions_for_video(
                self.video_path.name,
                timeline_csv=settings.timeline_csv,
            )
            self._state = SopStateMachine(actions, self.params.confirm_frames)
            # Publish the state handle on the Session so REST endpoints
            # (e.g. /skip-step) can poke it without a separate registry.
            if self._session_ref is not None:
                try:
                    setattr(self._session_ref, "_state", self._state)
                except Exception:
                    pass
            self.run_dir.mkdir(parents=True, exist_ok=True)
            (self.run_dir / "snapshots").mkdir(exist_ok=True)

            await self._source.open()
            fps = self._source.fps
            frame_id = 0
            feat_queue: deque = deque(maxlen=max(SOURCE_WINDOWS))
            # pred_history aligned with the longest LSTM window (~96 frames),
            # so smoothing spans roughly the same horizon as the model.
            pred_history: deque = deque(maxlen=max(SOURCE_WINDOWS))
            self._wall_origin = time.monotonic()
            self._last_pause_offset = 0.0
            paused_at: Optional[float] = None

            # Emit the initial step_started for step 0
            await on_step_started(StepStartedMessage(
                session_id=self.session_id,
                step_idx=0,
                show=self._state.actions[0].show,
                fine_label=self._state.actions[0].fine_label,
                label_cn=self._state.actions[0].fine_label,
            ))

            while not self.stop_event.is_set():
                # Pause gate
                await self.pause_event.wait()
                if self.stop_event.is_set():
                    break

                # Track pause spans so wall-clock doesn't tick during pause.
                if paused_at is None and not self.pause_event.is_set():
                    pass  # not paused
                if not self.pause_event.is_set() and paused_at is not None:
                    # Resuming
                    self._last_pause_offset += time.monotonic() - paused_at
                    paused_at = None
                if self.pause_event.is_set() and paused_at is None:
                    paused_at = time.monotonic()

                frame = await self._source.read()
                if frame is None:
                    break

                t_sec = frame_id / max(fps, 1e-3)
                wall_t = time.monotonic() - self._wall_origin - self._last_pause_offset
                frame_h, frame_w = frame.shape[:2]

                # ----- YOLO + MediaPipe in parallel ----- #
                # YOLO runs on its own executor; MediaPipe hands detection
                # only needs the raw frame (RGB), so it runs on a second
                # executor in parallel. Landmarks get drawn onto `vis`
                # *after* both finish so YOLO boxes are visible.
                yolo_future = self._loop.run_in_executor(
                    self._yolo_pool, self._yolo_detect, frame
                )
                mp_future = self._loop.run_in_executor(
                    self._mp_pool, self._mediapipe_hands_raw, frame
                )
                detections = await yolo_future
                hands_out = await mp_future

                if self.params.show_boxes and getattr(self, "_last_yolo_boxes", None) is not None:
                    vis = draw_yolo_boxes_cn(
                        frame,
                        self._last_yolo_boxes,
                        self.bundle.yolo_names,
                    )
                if self.params.show_keypoints and hands_out:
                    for hand in hands_out:
                        pts = self._landmarks_to_pixels(hand.get("landmarks", []), frame_w, frame_h)
                        if pts:
                            self._draw_hand_landmarks(vis, pts)

                # ----- Build feature row ----- #
                feat_queue.append(build_feature_row(detections, hands_out, frame_w, frame_h))

                # ----- Multi-scale vote ----- #
                current_pred = "background"
                expected_conf = 0.0
                top3: List[Tuple[str, float, str]] = []
                top3_text = "-"
                full_class_probs: List[float] = []
                expected_label_for_fusion = (
                    self._state.current_action.fine_label
                    if self._state.current_action else None
                )
                if len(feat_queue) >= min(SOURCE_WINDOWS):
                    feat_arr = np.stack(feat_queue, axis=0)
                    (
                        current_pred,
                        expected_conf,
                        top3,
                        top3_text,
                        full_class_probs,
                    ) = multi_scale_vote(
                        feat_arr, self.bundle, pred_history,
                        expected_label=expected_label_for_fusion,
                    )

                # ----- State machine update ----- #
                snapshot_path: Optional[str] = None
                completed_event = None
                # Manual skip: force-complete the current expected step.
                if self._state._skip_pending:
                    self._state._skip_pending = False
                    action = self._state.current_action
                    if action is not None:
                        action.done = True
                        action.done_time_sec = t_sec
                        completed_event = StepCompleteEvent(
                            index=action.index,
                            show=action.show,
                            fine_label=action.fine_label,
                            done_time_sec=t_sec,
                            done_time_beijing=to_beijing_time_str(),
                            snapshot_path=None,
                            confidence=0.0,
                        )
                        self._state.expected_idx += 1
                        self._state.current_hit = 0
                if (
                    self._state.current_action is not None
                    and full_class_probs
                    and completed_event is None
                ):
                    # `expected_conf` from fusion.py is already the
                    # softmax lookup of the expected class — same source
                    # the state machine and the frontend use.
                    per_window_confs = [expected_conf]
                    per_window_sibling = [0.0]
                    per_window_s1 = [0.0]

                    snapshot_path = None
                    completed_event = self._state.update(
                        t_sec=wall_t,
                        per_window_expected_confs=per_window_confs,
                        per_window_sibling_confs=per_window_sibling,
                        per_window_s1_sibling_confs=per_window_s1,
                        per_window_top3=[{lb: p for lb, p, cn in top3}],
                        lstm_conf_threshold=self.params.lstm_conf,
                        snapshot_path=None,
                        done_time_beijing=to_beijing_time_str(),
                    )
                    if completed_event is not None:
                        cur_act = self._state.actions[completed_event.index] if completed_event.index < len(self._state.actions) else None
                        logger.debug(
                            "STEP COMPLETE idx=%d wall_t=%.2f stage_start=%.2f csv=%.2f conf=%.3f",
                            completed_event.index, wall_t,
                            self._state.expected_stage_start_sec,
                            cur_act.min_duration_sec if cur_act else -1,
                            completed_event.confidence,
                        )
                        # Save snapshot now
                        if self.params.save_snapshots:
                            snapshot_path = save_snapshot(
                                vis, self.run_dir,
                                completed_event.index,
                                completed_event.fine_label,
                                t_sec,
                            )
                            completed_event.snapshot_path = snapshot_path
                            # Also persist onto the action so that
                            # serialize_progress() (consumed by the SOP
                            # step cards via the `state` message) carries
                            # the snapshot path. The `state` message
                            # arrives after `step_complete`, and the cards
                            # bind to `state.steps[i].snapshot_path` rather
                            # than to the `step_complete` event.
                            if cur_act is not None:
                                cur_act.snapshot_path = snapshot_path
                        # Emit step_complete
                        await on_step_complete(StepCompleteMessage(
                            session_id=self.session_id,
                            step_idx=completed_event.index,
                            show=completed_event.show,
                            fine_label=completed_event.fine_label,
                            label_cn=completed_event.fine_label,
                            confidence=completed_event.confidence,
                            t_sec=completed_event.done_time_sec,
                            done_time_beijing=completed_event.done_time_beijing,
                            snapshot_url=(
                                f"/api/sessions/{self.session_id}/snapshots/{completed_event.index}"
                                if snapshot_path else None
                            ),
                        ))
                        # Emit next step_started if there is one
                        if self._state.current_action is not None:
                            nxt = self._state.current_action
                            await on_step_started(StepStartedMessage(
                                session_id=self.session_id,
                                step_idx=nxt.index,
                                show=nxt.show,
                                fine_label=nxt.fine_label,
                                label_cn=nxt.fine_label,
                            ))

                # ----- State emit (every frame) ----- #
                cur_action = self._state.current_action
                await on_state(StateMessage(
                    session_id=self.session_id,
                    t_ms=int(wall_t * 1000),
                    seq=self._seq,
                    frame_id=frame_id,
                    fps=round(self._target_fps, 1),
                    current_pred=current_pred,
                    expected_show=(cur_action.show if cur_action else "DONE"),
                    expected_idx=self._state.expected_idx,
                    total=self._state.total,
                    confidence=round(float(expected_conf), 4),
                    hit_count=(cur_action.hit_count if cur_action else 0),
                    confirm_frames=self.params.confirm_frames,
                    top3=[Top3Item(label=lb, prob=round(p, 4), label_cn=cn) for lb, p, cn in top3],
                    yolo_conf=self.params.yolo_conf,
                    lstm_conf=self.params.lstm_conf,
                    steps=self._state.serialize_progress(),
                ))

                # ----- Frame emit (rate-limited) ----- #
                now_ms = time.time() * 1000
                if now_ms - self._last_emit_t_ms >= 1000.0 / self._target_fps:
                    b64, w, h = await self._loop.run_in_executor(
                        None, bgr_to_jpeg_b64, vis, settings.jpeg_quality, settings.max_frame_width
                    )
                    await on_frame(FrameMessage(
                        session_id=self.session_id,
                        t_ms=int(t_sec * 1000),
                        seq=self._seq,
                        w=w, h=h, data_b64=b64,
                    ))
                    self._last_emit_t_ms = now_ms

                self._seq += 1
                frame_id += 1

            # ----- Cleanup ----- #
            await self._source.close()
            # NOTE: do NOT close self.bundle.hands here — it's a shared
            # singleton owned by the app lifespan. Closing it once would
            # break every subsequent session (MediaPipe hands.process
            # raises "_graph is None" after close). The OS will reclaim
            # it on process shutdown.

            if self._state is not None:
                completed = sum(1 for a in self._state.actions if a.done)
                await on_finished(FinishedMessage(
                    session_id=self.session_id,
                    run_dir=str(self.run_dir),
                    completed=completed,
                    total=self._state.total,
                ))
        except Exception as e:
            logger.exception("Pipeline error")
            await on_error(ErrorMessage(
                session_id=self.session_id,
                code="pipeline_error",
                message=str(e),
            ))

    # ---------------------------------------------------------------- #
    # Packing-detection (feat/packing-detection branch)
    # ---------------------------------------------------------------- #

    async def _run_packing(
        self,
        on_frame: OnFrame,
        on_state: OnState,
        on_step_complete: OnStepComplete,
        on_step_started: OnStepStarted,
        on_finished: OnFinished,
        on_error: OnError,
    ) -> None:
        """YOLO-only loop driven by a PackingStateMachine DAG."""
        try:
            from .recipe import Recipe, RecipeStore, recipe_store
            from .state import PackingStateMachine

            if self.recipe is None:
                raise RuntimeError("packing mode requires a Recipe")
            assert isinstance(self.recipe, Recipe)

            self._packing_state = PackingStateMachine(
                self.recipe.steps,
                confirm_frames=self.params.confirm_frames,
            )
            # Publish the state handle on the Session.
            if self._session_ref is not None:
                try:
                    setattr(self._session_ref, "_state", self._packing_state)
                except Exception:
                    pass

            self.run_dir.mkdir(parents=True, exist_ok=True)
            (self.run_dir / "snapshots").mkdir(exist_ok=True)

            # Resolve YOLO via the cache.
            if self._yolo_cache is None:
                raise RuntimeError("packing mode requires yolo_cache to be set")
            self._cached_yolo = self._yolo_cache.get(Path(self.recipe.model_path))
            self._yolo_names = dict(self._cached_yolo.names)

            await self._source.open()
            fps = self._source.fps
            frame_id = 0
            self._wall_origin = time.monotonic()
            self._last_pause_offset = 0.0
            paused_at: Optional[float] = None
            finished_emitted = False

            while not self.stop_event.is_set():
                # Pause gate
                await self.pause_event.wait()
                if self.stop_event.is_set():
                    break

                # Track pause spans so wall-clock doesn't tick during pause.
                if not self.pause_event.is_set() and paused_at is not None:
                    self._last_pause_offset += time.monotonic() - paused_at
                    paused_at = None
                if self.pause_event.is_set() and paused_at is None:
                    paused_at = time.monotonic()

                frame = await self._source.read()
                if frame is None:
                    break

                t_sec = frame_id / max(fps, 1e-3)
                wall_t = time.monotonic() - self._wall_origin - self._last_pause_offset

                # ----- YOLO only ----- #
                detections = await self._loop.run_in_executor(
                    self._yolo_pool, self._yolo_packing_detect, frame
                )
                # We use the first active step's target_class as the
                # "current expected" — this drives what hits the UI ring.
                rs_active = self._packing_state.current_action
                expected_class = rs_active.recipe_step.target_class if rs_active else None
                best_conf = 0.0
                if expected_class is not None:
                    for d in detections:
                        if d.get("cls_name") == expected_class and d.get("conf", 0.0) > best_conf:
                            best_conf = float(d["conf"])

                # ----- State machine update ----- #
                events = self._packing_state.update(
                    t_sec=wall_t,
                    detections=detections,
                    done_time_beijing=to_beijing_time_str(),
                )

                # Save snapshots + emit step_complete for each event
                for ev in events:
                    cur_act = self._packing_state.step_by_index(
                        list(self._packing_state._steps.keys()).index(ev.id)
                    )
                    if self.params.save_snapshots:
                        try:
                            snap = save_snapshot(
                                frame, self.run_dir,
                                list(self._packing_state._steps.keys()).index(ev.id),
                                ev.target_class,
                                wall_t,
                            )
                            cur_act.snapshot_path = snap  # type: ignore[union-attr]
                        except Exception:
                            pass
                    idx = list(self._packing_state._steps.keys()).index(ev.id)
                    await on_step_complete(StepCompleteMessage(
                        session_id=self.session_id,
                        step_idx=idx,
                        show=ev.name,
                        fine_label=ev.target_class,
                        label_cn=ev.target_class,
                        confidence=ev.confidence,
                        t_sec=ev.done_at_sec,
                        done_time_beijing=ev.done_at_beijing,
                        snapshot_url=(
                            f"/api/sessions/{self.session_id}/snapshots/{idx}"
                            if cur_act and getattr(cur_act, "snapshot_path", None)
                            else None
                        ),
                    ))
                    # Emit step_started for any newly-active steps
                    for new_id in ev.newly_active_ids:
                        new_idx = list(self._packing_state._steps.keys()).index(new_id)
                        new_rs = self._packing_state._steps[new_id]
                        await on_step_started(StepStartedMessage(
                            session_id=self.session_id,
                            step_idx=new_idx,
                            show=new_rs.recipe_step.name,
                            fine_label=new_rs.recipe_step.target_class,
                            label_cn=new_rs.recipe_step.target_class,
                        ))

                # ----- State emit ----- #
                cur = self._packing_state.current_action
                await on_state(StateMessage(
                    session_id=self.session_id,
                    t_ms=int(wall_t * 1000),
                    seq=self._seq,
                    frame_id=frame_id,
                    fps=round(self._target_fps, 1),
                    current_pred=expected_class or "background",
                    expected_show=(cur.recipe_step.name if cur else "ALL DONE"),
                    expected_idx=self._packing_state.completed,
                    total=self._packing_state.total,
                    confidence=round(float(best_conf), 4),
                    hit_count=(cur.hit_count if cur else 0),
                    confirm_frames=self.params.confirm_frames,
                    top3=self._top3_for(detections),
                    yolo_conf=self.params.yolo_conf,
                    lstm_conf=0.0,
                    steps=self._packing_state.serialize_progress(),
                ))

                # ----- Frame emit (rate-limited) ----- #
                now_ms = time.time() * 1000
                if now_ms - self._last_emit_t_ms >= 1000.0 / self._target_fps:
                    vis = frame.copy()
                    if self.params.show_boxes and getattr(self, "_last_yolo_boxes", None) is not None:
                        vis = draw_yolo_boxes_cn(
                            frame, self._last_yolo_boxes, self._yolo_names
                        )
                    b64, w, h = await self._loop.run_in_executor(
                        None, bgr_to_jpeg_b64, vis, settings.jpeg_quality, settings.max_frame_width
                    )
                    await on_frame(FrameMessage(
                        session_id=self.session_id,
                        t_ms=int(wall_t * 1000),
                        seq=self._seq,
                        w=w, h=h, data_b64=b64,
                    ))
                    self._last_emit_t_ms = now_ms

                # ----- Early finish if all steps done ----- #
                if self._packing_state.is_all_done and not finished_emitted:
                    finished_emitted = True
                    # Don't break — let the video continue so the user
                    # can see the final state — but emit the finished
                    # event right away.
                    await on_finished(FinishedMessage(
                        session_id=self.session_id,
                        run_dir=str(self.run_dir),
                        completed=self._packing_state.completed,
                        total=self._packing_state.total,
                    ))

                self._seq += 1
                frame_id += 1

            # ----- Cleanup ----- #
            await self._source.close()

            if not finished_emitted and self._packing_state is not None:
                await on_finished(FinishedMessage(
                    session_id=self.session_id,
                    run_dir=str(self.run_dir),
                    completed=self._packing_state.completed,
                    total=self._packing_state.total,
                ))
        except Exception as e:
            logger.exception("Pipeline error (packing)")
            await on_error(ErrorMessage(
                session_id=self.session_id,
                code="pipeline_error",
                message=str(e),
            ))

    def _top3_for(self, detections: List[dict]) -> List[Top3Item]:
        """Aggregate detections into Top-3 for the WS state message."""
        agg: Dict[str, float] = {}
        for d in detections:
            agg[d["cls_name"]] = max(agg.get(d["cls_name"], 0.0), float(d["conf"]))
        top3 = sorted(agg.items(), key=lambda x: x[1], reverse=True)[:3]
        return [
            Top3Item(label=lb, prob=round(p, 4), label_cn=lb)
            for lb, p in top3
        ]

    # ------------- sync helpers run in executor ------------- #

    def _yolo_detect(self, frame: np.ndarray) -> list:
        res = self.bundle.yolo.predict(
            frame, verbose=False,
            conf=self.params.yolo_conf,
            device=self.bundle.device,
        )[0]
        self._last_yolo_boxes = res.boxes
        detections = []
        if res.boxes is not None:
            for box in res.boxes:
                cls_id = int(box.cls[0])
                x1, y1, x2, y2 = map(float, box.xyxy[0].tolist())
                detections.append({
                    "cls_name": self.bundle.yolo_names.get(cls_id, str(cls_id)),
                    "conf": float(box.conf[0]),
                    "xyxy": [x1, y1, x2, y2],
                })
        return detections

    def _yolo_packing_detect(self, frame: np.ndarray) -> list:
        """YOLO inference using the per-recipe cached model.

        Mirrors ``_yolo_detect`` but reads from ``self._cached_yolo``
        (loaded once at the start of ``_run_packing``) and uses
        ``self._yolo_names`` for label resolution.
        """
        yolo = getattr(self, "_cached_yolo", None) or self.bundle.yolo
        device = self.bundle.device if self.bundle is not None else "cpu"
        try:
            res = yolo.predict(
                frame, verbose=False,
                conf=self.params.yolo_conf,
                device=device,
            )[0]
        except Exception as e:
            # Most likely the recipe's weights file was just replaced
            # by a re-train (model_cache was evicted). Reload once.
            logger.warning("yolo.predict failed (%s) — reloading from cache", e)
            if self._yolo_cache is not None and self.recipe is not None:
                self._cached_yolo = self._yolo_cache.get(Path(self.recipe.model_path))
                self._yolo_names = dict(self._cached_yolo.names)
                yolo = self._cached_yolo
                res = yolo.predict(
                    frame, verbose=False,
                    conf=self.params.yolo_conf,
                    device=device,
                )[0]
            else:
                raise
        self._last_yolo_boxes = res.boxes
        names = getattr(self, "_yolo_names", None) or (dict(yolo.names) if yolo else {})
        detections = []
        if res.boxes is not None:
            for box in res.boxes:
                cls_id = int(box.cls[0])
                x1, y1, x2, y2 = map(float, box.xyxy[0].tolist())
                detections.append({
                    "cls_name": names.get(cls_id, str(cls_id)),
                    "conf": float(box.conf[0]),
                    "xyxy": [x1, y1, x2, y2],
                })
        return detections

    def _mediapipe_hands(self, frame: np.ndarray, vis: np.ndarray) -> list:
        """Legacy serial path (kept for tests / fallback). Mutates `vis`."""
        rgb_raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        hands_out = self._mediapipe_hands_raw(frame, rgb_input=rgb_raw)
        if self.params.show_keypoints and hands_out:
            for hand in hands_out:
                pts = self._landmarks_to_pixels(hand.get("landmarks", []), vis.shape[1], vis.shape[0])
                if pts:
                    self._draw_hand_landmarks(vis, pts)
        self._last_vis = vis
        return hands_out

    def _mediapipe_hands_raw(
        self,
        frame: np.ndarray,
        rgb_input: Optional[np.ndarray] = None,
    ) -> list:
        """Pure detection — does NOT touch the visualization canvas.

        Returns a list of {"hand_index", "landmarks": [[x,y,z] normalized, ...]}.
        Safe to call from a worker thread that owns its own copy of `frame`.
        """
        rgb_raw = rgb_input if rgb_input is not None else cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        if self.bundle.hands is None or getattr(self.bundle.hands, "_graph", None) is None:
            from .models import _load_mp_hands
            try:
                self.bundle.hands = _load_mp_hands()
                logger.warning("MediaPipe hands graph was None — re-initialized on the fly")
            except Exception as e:
                logger.error("Failed to (re)initialize MediaPipe hands: %s", e)
                return []
        hr = self.bundle.hands.process(rgb_raw)
        hands_out = []
        if hr.multi_hand_landmarks:
            for hidx, hand_lm in enumerate(hr.multi_hand_landmarks):
                lms = [[float(lm.x), float(lm.y), float(lm.z)] for lm in hand_lm.landmark]
                hands_out.append({"hand_index": hidx, "landmarks": lms})
        return hands_out

    @staticmethod
    def _landmarks_to_pixels(landmarks, frame_w: int, frame_h: int):
        if not landmarks:
            return None
        return [(int(lm[0] * frame_w), int(lm[1] * frame_h)) for lm in landmarks[:21]]

    @staticmethod
    def _draw_hand_landmarks(vis: np.ndarray, pts) -> None:
        """Draw hand landmarks on `vis` given pixel-space points."""
        if not pts:
            return
        # Connections
        CONNECTIONS = [
            (0, 1), (1, 2), (2, 3), (3, 4),
            (0, 5), (5, 6), (6, 7), (7, 8),
            (5, 9), (9, 10), (10, 11), (11, 12),
            (9, 13), (13, 14), (14, 15), (15, 16),
            (13, 17), (17, 18), (18, 19), (19, 20),
            (0, 17),
        ]
        for a, b in CONNECTIONS:
            if 0 <= a < len(pts) and 0 <= b < len(pts):
                cv2.line(vis, pts[a], pts[b], (0, 220, 120), 4, cv2.LINE_AA)
        for p in pts:
            cv2.circle(vis, p, 5, (0, 255, 140), -1, cv2.LINE_AA)
