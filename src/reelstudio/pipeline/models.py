"""Versioned orchestration contracts for Phase 19."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

ExecutionMode = Literal["evaluation", "production"]


@dataclass(frozen=True)
class PipelineConfig:
    schema_version: int = 1
    candidates_per_language: int = 3
    shortlist_count: int = 3
    render_limit: int = 3
    final_count: int = 2
    max_correction_attempts: int = 1
    max_rerenders_per_candidate: int = 1
    languages: tuple[str, ...] = ("English", "Hindi", "Hinglish")

    def __post_init__(self) -> None:
        if self.schema_version != 1:
            raise ValueError("Unsupported pipeline configuration version.")
        if not 1 <= self.candidates_per_language <= 6:
            raise ValueError("Candidates per language must be 1..6.")
        if not 1 <= self.shortlist_count <= 12:
            raise ValueError("Shortlist count must be 1..12.")
        if not 1 <= self.render_limit <= self.shortlist_count:
            raise ValueError("Render limit must be between one and shortlist_count.")
        if not 1 <= self.final_count <= 2:
            raise ValueError("Final count must be one or two.")
        if self.max_correction_attempts > 3 or self.max_rerenders_per_candidate > 2:
            raise ValueError("Pipeline correction bounds exceed supported safety limits.")
        if self.languages != ("English", "Hindi", "Hinglish"):
            raise ValueError("Pipeline language set must be English, Hindi and Hinglish.")

    @property
    def generation_target(self) -> int:
        return self.candidates_per_language * len(self.languages)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PipelinePlan:
    mode: ExecutionMode
    live_generation: bool
    candidate_target: int
    shortlist_target: int
    render_limit: int
    final_limit: int
    provider_request_ceiling: int
    stage_order: tuple[str, ...]
    blockers: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PipelineResult:
    session_id: str
    mode: ExecutionMode
    status: str
    generated: int
    rejected: int
    shortlisted: int
    rendered: int
    selected: int
    provider_requests: int
    elapsed_seconds: float
    output_directory: Path
    gallery_path: Path
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["output_directory"] = str(self.output_directory)
        result["gallery_path"] = str(self.gallery_path)
        return result
