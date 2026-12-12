from pathlib import Path

import pytest

from reelstudio.config import ConfigurationError, load_settings
from reelstudio.paths import find_project_root


def test_configuration_loading(project_root: Path) -> None:
    settings = load_settings(project_root)

    assert settings.project.name == "ReelStudio"
    assert settings.generation.daily_reel_count == 2
    assert settings.generation.resolution_width == 1080
    assert settings.generation.resolution_height == 1920
    assert settings.generation.languages == ["English", "Hindi", "Hinglish"]
    assert settings.operation.free_tier_only is True


def test_invalid_configuration(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "settings.yaml").write_text(
        (
            "project:\n"
            "  name: ReelStudio\n"
            "  version: 0.1.0\n"
            "  development_phase: 1\n"
            "generation:\n"
            "  daily_reel_count: 0\n"
            "  resolution:\n"
            "    width: 1080\n"
            "    height: 1920\n"
            "  aspect_ratio: '9:16'\n"
            "  frame_rate: 30\n"
            "  languages: [English]\n"
            "  categories: [love]\n"
            "  background_types: [static_image]\n"
            "paths:\n"
            "  output: output\n"
            "  cache: cache\n"
            "  logs: logs\n"
            "  data: data\n"
            "operation:\n"
            "  free_tier_only: true\n"
            "  scheduling:\n"
            "    enabled: false\n"
            "    preferred_time: '09:00'\n"
            "  ai_providers:\n"
            "    primary: gemini\n"
            "    fallback: groq\n"
            "  resource_limits:\n"
            "    max_cpu_percent: 80\n"
            "    max_memory_percent: 80\n"
        ),
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError, match="at least 1"):
        load_settings(tmp_path)


def test_project_root_resolution(project_root: Path, monkeypatch) -> None:
    nested = project_root / "cache" / "nested" / "working"
    nested.mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(nested)

    assert find_project_root(nested) == project_root


def test_directory_resolution(project_root: Path) -> None:
    assert (project_root / "config" / "settings.yaml").is_file()
