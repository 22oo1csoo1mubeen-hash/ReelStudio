"""Small rotating JSONL logs containing operational fields only."""

from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import Lock
from typing import Any

_LOCK = Lock()
_HANDLERS: dict[Path, RotatingFileHandler] = {}


def log_pipeline_transition(
    root: Path, *, session_id: str, stage: str, status: str, payload: dict[str, Any]
) -> None:
    """Write a redacted stage event; deliberately omit arbitrary payload and operation keys."""
    path = (root / "logs" / "pipeline.jsonl").resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        handler = _HANDLERS.get(path)
        if handler is None:
            handler = RotatingFileHandler(
                path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
            handler.setFormatter(logging.Formatter("%(message)s"))
            _HANDLERS[path] = handler
        logger = logging.getLogger(f"reelstudio.pipeline.{path}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if handler not in logger.handlers:
            logger.addHandler(handler)
        fields: dict[str, Any] = {
            "event": "pipeline_transition",
            "session_id": session_id,
            "stage": stage,
            "status": status,
        }
        for key in ("elapsed_seconds", "duration_seconds", "provider_requests"):
            value = payload.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                fields[key] = value
        logger.info(json.dumps(fields, ensure_ascii=True, separators=(",", ":")))
