"""Resolve local FFmpeg tools without changing the machine PATH."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


class MediaToolError(RuntimeError):
    """Raised when required FFmpeg tools or encoders are unavailable."""


@dataclass(frozen=True)
class MediaTools:
    ffmpeg: Path
    ffprobe: Path
    encoder: str = "libx264"

    def inspect(self) -> dict[str, str | bool]:
        version = subprocess.run(
            [str(self.ffmpeg), "-hide_banner", "-version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
        if version.returncode != 0:
            raise MediaToolError("FFmpeg version query failed.")
        encoders = subprocess.run(
            [str(self.ffmpeg), "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
        available = encoders.returncode == 0 and self.encoder in encoders.stdout
        if not available:
            raise MediaToolError(f"Required CPU video encoder {self.encoder!r} is unavailable.")
        return {
            "ffmpeg_version": version.stdout.splitlines()[0].removeprefix("ffmpeg version "),
            "ffmpeg_path": str(self.ffmpeg),
            "ffprobe_path": str(self.ffprobe),
            "encoder": self.encoder,
            "encoder_available": available,
        }


def resolve_media_tools() -> MediaTools:
    configured_bin = os.environ.get("REELSTUDIO_FFMPEG_BIN")
    if configured_bin:
        bin_dir = Path(configured_bin)
        ffmpeg_path = bin_dir / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        ffprobe_path = bin_dir / ("ffprobe.exe" if os.name == "nt" else "ffprobe")
        if ffmpeg_path.is_file() and ffprobe_path.is_file():
            tools = MediaTools(ffmpeg_path, ffprobe_path)
            tools.inspect()
            return tools
        raise MediaToolError(
            "REELSTUDIO_FFMPEG_BIN must name a directory containing FFmpeg and FFprobe."
        )
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg and ffprobe:
        tools = MediaTools(Path(ffmpeg), Path(ffprobe))
        tools.inspect()
        return tools

    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        package_root = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
        candidates = sorted(
            package_root.glob("Gyan.FFmpeg*/*full_build/bin"),
            reverse=True,
        )
        for bin_dir in candidates:
            ffmpeg_path, ffprobe_path = bin_dir / "ffmpeg.exe", bin_dir / "ffprobe.exe"
            if ffmpeg_path.is_file() and ffprobe_path.is_file():
                tools = MediaTools(ffmpeg_path, ffprobe_path)
                tools.inspect()
                return tools
    raise MediaToolError(
        "FFmpeg and FFprobe were not found on PATH or in the current user's WinGet FFmpeg package."
    )
