"""Validated loading of conservative intelligence-layer settings."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from reelstudio.intelligence.registry import MODEL_REGISTRY
from reelstudio.intelligence.service import IntelligenceClient


def load_intelligence_client(project_root: Path) -> IntelligenceClient:
    path = project_root / "config" / "intelligence.yaml"
    try:
        value: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError("Intelligence configuration could not be read") from exc
    if not isinstance(value, dict):
        raise ValueError("Intelligence configuration must be a mapping")
    if value.get("free_tier_only") is not True:
        raise ValueError("AI providers must remain restricted to verified free-tier models")
    provider = value.get("provider")
    spec = MODEL_REGISTRY.get(provider) if isinstance(provider, str) else None
    if spec is None or not spec.enabled or not spec.free_tier_eligible:
        raise ValueError("Configured provider is not on the verified free-tier allowlist")
    if value.get("model") != spec.model:
        raise ValueError("Configured model is outside the verified model allowlist")
    return IntelligenceClient(
        project_root,
        daily_request_limit=_optional_positive_integer(value, "daily_request_limit"),
        daily_estimated_token_limit=_optional_positive_integer(
            value, "daily_estimated_input_token_limit"
        ),
        minimum_interval_seconds=_number(value, "minimum_interval_seconds", 1.5),
        max_attempts=_integer(value, "max_attempts", 2),
        timeout_seconds=_number(value, "timeout_seconds", 90),
    )


def _optional_positive_integer(value: dict[str, Any], name: str) -> int | None:
    result = value.get(name)
    if result is None:
        return None
    if isinstance(result, bool) or not isinstance(result, int) or result < 1:
        raise ValueError(f"{name} must be null or a positive integer")
    return result


def _integer(value: dict[str, Any], name: str, default: int) -> int:
    result = value.get(name, default)
    if isinstance(result, bool) or not isinstance(result, int) or result < 1:
        raise ValueError(f"{name} must be a positive integer")
    return result


def _number(value: dict[str, Any], name: str, default: float) -> float:
    result = value.get(name, default)
    if isinstance(result, bool) or not isinstance(result, (int, float)):
        raise ValueError(f"{name} must be numeric")
    return float(result)
