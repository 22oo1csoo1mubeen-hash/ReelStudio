from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SemanticAnalysisRequest:
    reference_id: str
    technical_observations: Mapping[str, object]
    visual_observations: Mapping[str, object]
    manual_annotations: Mapping[str, object]


@dataclass(frozen=True)
class SemanticAnalysisResult:
    observations: Mapping[str, object]
    confidence: str | None
    provider: str
    external_services_used: bool


class SemanticAnalyzer(Protocol):
    def analyze(self, request: SemanticAnalysisRequest) -> SemanticAnalysisResult: ...
