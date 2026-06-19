"""WebSocket handlers for live session streaming."""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from .manager import manager
from ..core.session import SessionRegistry
from ..core.pipeline import RuntimeParams
from ..schemas import (
    ClientHello,
    ClientPause,
    ClientResume,
    ClientSetParams,
    ClientStop,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_state_models(request_or_app):
    """Helper: locate app.state from a Request or WebSocket object."""
    return request_or_app.app.state


async def _handle_set_params(ws: WebSocket, session, msg: ClientSetParams):
    pipeline_params = getattr(session, "_params", None)
    if pipeline_params is None:
        return
    pipeline_params.update(
        yolo_conf=msg.yolo_conf,
        lstm_conf=msg.lstm_conf,
        confirm_frames=msg.confirm_frames,
        show_boxes=msg.show_boxes,
        show_keypoints=msg.show_keypoints,
        save_snapshots=msg.save_snapshots,
    )


@router.websocket("/ws/session/{session_id}")
async def session_ws(ws: WebSocket, session_id: str):
    state = ws.app.state
    registry: SessionRegistry = state.sessions
    session = registry.get(session_id)
    if session is None:
        await ws.close(code=4404, reason="session not found")
        return

    await manager.connect(session_id, ws)
    try:
        # Send a hello
        await manager.send(session_id, {
            "type": "hello",
            "session_id": session_id,
            "video_name": session.video_name,
        })
        async for raw in ws.iter_text():
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            t = msg.get("type")
            if t == "hello":
                # ignore duplicates
                pass
            elif t == "pause":
                session.pause_event.clear()
                session.paused = True
                await manager.send(session_id, {"type": "ack", "cmd": "pause"})
            elif t == "resume":
                session.pause_event.set()
                session.paused = False
                await manager.send(session_id, {"type": "ack", "cmd": "resume"})
            elif t == "stop":
                session.stop_event.set()
                session.pause_event.set()
                await manager.send(session_id, {"type": "ack", "cmd": "stop"})
            elif t == "set_params":
                try:
                    parsed = ClientSetParams.model_validate(msg)
                    await _handle_set_params(ws, session, parsed)
                    await manager.send(session_id, {"type": "ack", "cmd": "set_params"})
                except Exception as e:
                    await manager.send(session_id, {
                        "type": "error", "session_id": session_id,
                        "code": "bad_params", "message": str(e),
                    })
            else:
                await manager.send(session_id, {
                    "type": "error", "session_id": session_id,
                    "code": "unknown_cmd", "message": f"unknown type: {t}",
                })
    except WebSocketDisconnect:
        logger.info("WS disconnected: %s", session_id)
    except Exception as e:
        logger.exception("WS error on %s: %s", session_id, e)
    finally:
        manager.disconnect(session_id, ws)
