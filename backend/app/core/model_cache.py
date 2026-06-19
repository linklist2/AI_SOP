"""Thread-safe LRU cache for YOLO models keyed by absolute path.

Each product recipe binds to a separate YOLO weights file
(`backend/models/yolo/recipes/{id}/best.pt`). Loading a YOLOv8s model
costs ~22 MB of GPU/CPU memory and a one-time disk read. We avoid
loading every recipe up front by lazy-loading on first use, and we cap
the cache to keep total memory bounded — when the cache is full and a
new path is requested, the least-recently-used model is evicted.

Note: this class is intentionally framework-agnostic. It does NOT
import from `core.config` so it stays unit-testable.
"""
from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class YoloModelCache:
    """LRU cache wrapping ``ultralytics.YOLO`` instances."""

    def __init__(self, max_size: int = 2) -> None:
        if max_size < 1:
            raise ValueError("max_size must be >= 1")
        self._max = int(max_size)
        self._cache: "OrderedDict[str, object]" = OrderedDict()
        self._lock = threading.Lock()

    def get(self, model_path: Path):
        """Return a cached YOLO instance for ``model_path``, loading if needed.

        Raises FileNotFoundError if the weights file does not exist.
        """
        from ultralytics import YOLO  # heavy import; defer

        path = Path(model_path).resolve()
        key = str(path)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
            if not path.exists():
                raise FileNotFoundError(f"YOLO weights not found: {path}")
            if len(self._cache) >= self._max:
                evicted_key, _ = self._cache.popitem(last=False)
                logger.info("YoloModelCache: evicting %s", evicted_key)
            logger.info("YoloModelCache: loading %s", key)
            model = YOLO(str(path))
            self._cache[key] = model
            return model

    def evict(self, model_path: Path) -> bool:
        """Drop a single model from the cache. Returns True if it was present."""
        key = str(Path(model_path).resolve())
        with self._lock:
            return self._cache.pop(key, None) is not None

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._cache)

    def cached_paths(self) -> list[Path]:
        with self._lock:
            return [Path(k) for k in self._cache.keys()]


# Convenience factory — but do NOT instantiate the singleton here.
# The lifespan handler in main.py owns the single shared instance so
# tests can build isolated caches.
