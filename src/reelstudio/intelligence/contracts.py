"""Shared intelligence request, response, capability and model contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Capability(StrEnum):
    TEXT = "text_generation"
    STRUCTURED = "structured_output"
    REASONING = "reasoning"
    VISION = "visual_understanding"


@dataclass(frozen=True)
class ModelSpec:
    provider: str
    model: str
    capabilities: frozenset[Capability]
    free_tier_eligible: bool
    verified_on: str
    modalities: tuple[str, ...] = ("text",)
    enabled: bool = True
    availability_note: str = ""


@dataclass(frozen=True)
class IntelligenceRequest:
    task: str
    prompt: str
    capabilities: frozenset[Capability] = frozenset({Capability.TEXT})
    template_id: str | None = None
    language: str | None = None
    response_schema: dict[str, Any] | None = None
    system_instruction: str | None = None
    temperature: float = 0.7
    max_output_tokens: int = 512
    context: str | None = None
    image_data: bytes | None = None
    image_mime_type: str = "image/png"


@dataclass(frozen=True)
class IntelligenceResponse:
    content: str
    data: dict[str, Any] | list[Any] | None
    provider: str
    model: str
    routing_reason: str
    elapsed_seconds: float
    reported_input_tokens: int | None = None
    reported_output_tokens: int | None = None
    response_headers: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderStatus:
    name: str
    configured: bool
    eligible: bool
    model: str | None
    capabilities: tuple[str, ...]
    note: str = ""


class IntelligenceError(RuntimeError):
    """Safe, user-facing intelligence-layer failure."""

    def __init__(self, message: str, *, code: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class UnsupportedCapabilityError(IntelligenceError):
    """No eligible configured model can satisfy the requested capability."""
