"""Reversible creative profile configuration (V9 final active, V8/V7 instant rollback)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml

CreativeProfileName = Literal["v7", "v8", "v9", "v10"]


@dataclass(frozen=True)
class CreativeProfileConfig:
    active_profile: CreativeProfileName = "v10"
    enable_ai_critic: bool = False
    experience_target_share: float = 0.50
    max_critic_items_per_batch: int = 18


def load_creative_profile(root: Path | None = None) -> CreativeProfileConfig:
    """Load config/creative.yaml with safe reversible defaults and optional env override."""
    data: dict[str, object] = {}
    if root is not None:
        path = root / "config" / "creative.yaml"
        if path.is_file():
            try:
                loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except (OSError, yaml.YAMLError):
                data = {}
    raw_profile = (
        str(os.environ.get("REELSTUDIO_CREATIVE_PROFILE") or data.get("active_profile") or "v10")
        .strip()
        .lower()
    )
    profile: CreativeProfileName = (
        raw_profile if raw_profile in {"v7", "v8", "v9", "v10"} else "v10"  # type: ignore[assignment]
    )
    env_critic = os.environ.get("REELSTUDIO_ENABLE_AI_CRITIC")
    if env_critic is not None:
        enable_critic = env_critic.strip().lower() in {"1", "true", "yes", "on"}
    else:
        enable_critic = bool(data.get("enable_ai_critic", False))
    try:
        exp_share = float(data.get("experience_target_share", 0.50))
    except (TypeError, ValueError):
        exp_share = 0.50
    exp_share = max(0.25, min(0.75, exp_share))
    try:
        max_critic = int(data.get("max_critic_items_per_batch", 18))
    except (TypeError, ValueError):
        max_critic = 18
    max_critic = max(1, min(30, max_critic))
    return CreativeProfileConfig(
        active_profile=profile,
        enable_ai_critic=enable_critic,
        experience_target_share=exp_share,
        max_critic_items_per_batch=max_critic,
    )
