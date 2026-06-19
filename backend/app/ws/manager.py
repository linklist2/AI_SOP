"""WebSocket connection manager with backpressure handling."""
from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from typing import Any, Dict, Set

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Track active WebSocket connections per session_id.

    Backpressure: ``send`` has a short timeout. On TimeoutError we
    increment a dropped counter and skip the frame; ``state`` messages
    are always sent.
    """

    def __init__(self, send_timeout: float = 0.1):
        self._conns: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._send_timeout = send_timeout
        self._dropped: Dict[str, int] = defaultdict(int)
        self._consecutive_drops: Dict[str, int] = defaultdict(int)

    async def connect(self, session_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._conns[session_id].add(ws)
        self._consecutive_drops[session_id] = 0

    def disconnect(self, session_id: str, ws: WebSocket) -> None:
        self._conns[session_id].discard(ws)
        if not self._conns[session_id]:
            self._conns.pop(session_id, None)

    @property
    def is_connected(self, session_id: str) -> bool:
        return bool(self._conns.get(session_id))

    async def send(self, session_id: str, payload: dict) -> bool:
        """Send a JSON payload to all sockets on this session.

        Returns True on success, False if the connection is unhealthy
        (caller may decide to drop or close).
        """
        if not self._conns.get(session_id):
            return False
        text = json.dumps(payload, ensure_ascii=False, default=str)
        dead: list[WebSocket] = []
        for ws in list(self._conns[session_id]):
            try:
                await asyncio.wait_for(ws.send_text(text), timeout=self._send_timeout)
            except asyncio.TimeoutError:
                self._dropped[session_id] += 1
                self._consecutive_drops[session_id] += 1
                logger.warning(
                    "WS send timeout on session %s, dropped=%d, consec=%d",
                    session_id, self._dropped[session_id], self._consecutive_drops[session_id],
                )
                continue
            except Exception as e:
                logger.debug("WS send error on session %s: %s", session_id, e)
                dead.append(ws)
                continue
            self._consecutive_drops[session_id] = 0
        for ws in dead:
            self._conns[session_id].discard(ws)
        if self._consecutive_drops[session_id] >= 10:
            # Force-close all sockets on this session to let the client reconnect.
            for ws in list(self._conns[session_id]):
                try:
                    await ws.close()
                except Exception:
                    pass
            self._conns.pop(session_id, None)
            return False
        return True

    def dropped_count(self, session_id: str) -> int:
        return self._dropped[session_id]


manager = ConnectionManager()
