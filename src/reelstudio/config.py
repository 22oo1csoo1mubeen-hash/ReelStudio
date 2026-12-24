from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class ConfigurationError(Exception):
    """Raised when ReelStudio configuration is missing or invalid."""


@dataclass(frozen=True)
class ProjectSettings:
    name: str
    version: str
    development_phase: int


@dataclass(frozen=True)
class GenerationSettings:
    daily_reel_count: int
    resolution_width: int
    resolution_height: int
    aspect_ratio: str
    frame_rate: int
    languages: list[str]
    categories: list[str]
    background_types: list[str]
    output_script: str = "Latin"


@dataclass(frozen=True)
class PathSettings:
    output: str
    cache: str
    logs: str
    data: str


@dataclass(frozen=True)
class OperationSettings:
    free_tier_only: bool
    scheduling_enabled: bool
    preferred_time: str
    ai_primary: str
    ai_fallback: str
    max_cpu_percent: int
    max_memory_percent: int


@dataclass(frozen=True)
class Settings:
    project: ProjectSettings
    generation: GenerationSettings
    paths: PathSettings
    operation: OperationSettings


def load_settings(project_root: Path) -> Settings:
    path = project_root / "config" / "settings.yaml"
    if not path.is_file():
        raise ConfigurationError(f"Configuration file not found: {path}")

    try:
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
    except yaml.YAMLError as exc:
        raise ConfigurationError(f"Invalid YAML in {path}: {exc}") from exc
    except OSError as exc:
        raise ConfigurationError(f"Could not read {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ConfigurationError(f"Configuration root must be a mapping: {path}")

    try:
        project = _mapping(data, "project")
        generation = _mapping(data, "generation")
        paths = _mapping(data, "paths")
        operation = _mapping(data, "operation")

        resolution = _mapping(generation, "resolution")
        scheduling = _mapping(operation, "scheduling")
        ai_providers = _mapping(operation, "ai_providers")
        resource_limits = _mapping(operation, "resource_limits")

        phase = _int(project, "development_phase", minimum=0)
        reel_count = _int(generation, "daily_reel_count", minimum=1)
        width = _int(resolution, "width", minimum=1)
        height = _int(resolution, "height", minimum=1)
        frame_rate = _int(generation, "frame_rate", minimum=1)

        languages = _string_list(generation, "languages")
        output_script = generation.get("output_script", "Latin")
        if output_script != "Latin":
            raise ConfigurationError("generation.output_script must be Latin for Reel text")
        categories = _string_list(generation, "categories")
        background_types = _string_list(generation, "background_types")

        free_tier_only = operation.get("free_tier_only")
        if not isinstance(free_tier_only, bool):
            raise ConfigurationError("operation.free_tier_only must be true or false")

        scheduling_enabled = scheduling.get("enabled")
        if not isinstance(scheduling_enabled, bool):
            raise ConfigurationError("operation.scheduling.enabled must be true or false")

        max_cpu = _int(resource_limits, "max_cpu_percent", minimum=1, maximum=100)
        max_memory = _int(resource_limits, "max_memory_percent", minimum=1, maximum=100)

        return Settings(
            project=ProjectSettings(
                name=_required_string(project, "name"),
                version=_required_string(project, "version"),
                development_phase=phase,
            ),
            generation=GenerationSettings(
                daily_reel_count=reel_count,
                resolution_width=width,
                resolution_height=height,
                aspect_ratio=_required_string(generation, "aspect_ratio"),
                frame_rate=frame_rate,
                languages=languages,
                output_script=output_script,
                categories=categories,
                background_types=background_types,
            ),
            paths=PathSettings(
                output=_required_string(paths, "output"),
                cache=_required_string(paths, "cache"),
                logs=_required_string(paths, "logs"),
                data=_required_string(paths, "data"),
            ),
            operation=OperationSettings(
                free_tier_only=free_tier_only,
                scheduling_enabled=scheduling_enabled,
                preferred_time=_required_string(scheduling, "preferred_time"),
                ai_primary=_required_string(ai_providers, "primary"),
                ai_fallback=_required_string(ai_providers, "fallback"),
                max_cpu_percent=max_cpu,
                max_memory_percent=max_memory,
            ),
        )
    except KeyError as exc:
        raise ConfigurationError(f"Missing required configuration key: {exc.args[0]}") from exc
    except TypeError as exc:
        raise ConfigurationError(f"Invalid configuration structure: {exc}") from exc


def _mapping(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise ConfigurationError(f"Configuration key '{key}' must be a mapping")
    return value


def _required_string(parent: dict[str, Any], key: str) -> str:
    value = parent.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(f"Configuration key '{key}' must be a non-empty string")
    return value


def _int(
    parent: dict[str, Any],
    key: str,
    *,
    minimum: int,
    maximum: int | None = None,
) -> int:
    value = parent.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigurationError(f"Configuration key '{key}' must be an integer")
    if value < minimum:
        raise ConfigurationError(f"Configuration key '{key}' must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ConfigurationError(f"Configuration key '{key}' must be at most {maximum}")
    return value


def _string_list(parent: dict[str, Any], key: str) -> list[str]:
    value = parent.get(key)
    if not isinstance(value, list) or not value:
        raise ConfigurationError(f"Configuration key '{key}' must be a non-empty list")
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise ConfigurationError(f"Configuration key '{key}' must contain only non-empty strings")
    return value
