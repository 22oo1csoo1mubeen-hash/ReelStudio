"""Capability routing, bounded provider calls, structured validation and usage tracking."""

from __future__ import annotations

import json
import random
import time
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from reelstudio.intelligence.contracts import (
    IntelligenceError,
    IntelligenceRequest,
    IntelligenceResponse,
    ProviderStatus,
    UnsupportedCapabilityError,
)
from reelstudio.intelligence.providers import GeminiProvider, MockProvider, Provider
from reelstudio.intelligence.registry import MODEL_REGISTRY
from reelstudio.intelligence.usage import UsageLedger
from reelstudio.references.semantic_providers import SemanticProviderError


class IntelligenceClient:
    """Single entry point for text, structured reasoning and optional vision tasks."""

    def __init__(
        self,
        project_root: Path,
        *,
        daily_request_limit: int | None = None,
        daily_estimated_token_limit: int | None = None,
        minimum_interval_seconds: float = 1.5,
        max_attempts: int = 2,
        timeout_seconds: float = 90,
        providers: dict[str, Provider] | None = None,
        sleep=time.sleep,
    ) -> None:
        if (daily_request_limit is not None and daily_request_limit < 1) or (
            daily_estimated_token_limit is not None and daily_estimated_token_limit < 1
        ):
            raise ValueError("Configured local request and token limits must be positive")
        if not 0 <= minimum_interval_seconds <= 60:
            raise ValueError("Request pacing must be between zero and 60 seconds")
        if not 1 <= max_attempts <= 4:
            raise ValueError("Maximum attempts must be between one and four")
        self.project_root = project_root
        self.daily_request_limit = daily_request_limit
        self.daily_estimated_token_limit = daily_estimated_token_limit
        self.minimum_interval_seconds = minimum_interval_seconds
        self.max_attempts = max_attempts
        self.sleep = sleep
        self._last_request_at = 0.0
        self.ledger = UsageLedger(project_root / "data" / "intelligence.sqlite3")
        self.providers = providers or {
            "gemini": GeminiProvider(
                model=MODEL_REGISTRY["gemini"].model, timeout_seconds=timeout_seconds
            ),
            "mock": MockProvider(),
        }

    def provider_status(self, *, include_mock: bool = True) -> list[ProviderStatus]:
        values = []
        for name, spec in MODEL_REGISTRY.items():
            provider = self.providers.get(name)
            values.append(
                ProviderStatus(
                    name,
                    bool(provider and provider.configured()),
                    bool(spec.enabled and spec.free_tier_eligible),
                    spec.model,
                    tuple(sorted(cap.value for cap in spec.capabilities)),
                    spec.availability_note,
                )
            )
        if include_mock:
            mock = self.providers.get("mock")
            if mock:
                values.append(
                    ProviderStatus(
                        "mock",
                        True,
                        True,
                        mock.spec.model,
                        tuple(sorted(cap.value for cap in mock.spec.capabilities)),
                        "Offline deterministic provider",
                    )
                )
        return values

    def generate(
        self,
        request: IntelligenceRequest,
        *,
        offline: bool = False,
        allow_private_context: bool = False,
    ) -> IntelligenceResponse:
        provider, reason = self._route(request, offline=offline)
        if request.context and not allow_private_context:
            raise IntelligenceError(
                "Private Knowledge Base context requires separate "
                "external-transmission authorization",
                code="private_context_not_authorized",
            )
        if request.template_id and not request.system_instruction:
            from reelstudio.intelligence.prompts import get_template

            request = replace(
                request, system_instruction=get_template(request.template_id).system_instruction
            )
        if not offline:
            cooldown = self.ledger.cooldown_remaining(provider.spec.provider)
            if cooldown > 0:
                raise IntelligenceError(
                    f"Provider cooldown is active for about {int(cooldown)} more seconds",
                    code="provider_cooldown",
                    retryable=True,
                )
        estimate = max(
            1,
            (
                len(request.prompt)
                + len(request.system_instruction or "")
                + len(request.context or "")
            )
            // 4,
        )
        usage = self.ledger.summary(provider=provider.spec.provider)
        if self.daily_estimated_token_limit is not None:
            if (
                usage["estimated_input_tokens"]
                + usage["reserved_output_tokens"]
                + estimate
                + request.max_output_tokens
                > self.daily_estimated_token_limit
            ):
                raise IntelligenceError(
                    "Local estimated-token budget is exhausted", code="local_token_budget"
                )
        try:
            request_id = self.ledger.reserve(
                provider.spec.provider,
                provider.spec.model,
                request.task,
                estimate,
                request.max_output_tokens,
                self.daily_request_limit,
            )
        except RuntimeError as exc:
            raise IntelligenceError(str(exc), code="local_request_budget") from exc
        started = time.monotonic()
        for attempt in range(self.max_attempts):
            remaining = (
                0
                if offline
                else self.ledger.schedule_attempt(
                    provider.spec.provider, self.minimum_interval_seconds
                )
            )
            if remaining > 0:
                self.sleep(remaining)
            self.ledger.attempt(request_id)
            try:
                content, raw_response = provider.generate(request)
                data = (
                    parse_and_validate(content, request.response_schema)
                    if request.response_schema
                    else None
                )
                usage_meta = _usage(raw_response)
                elapsed = time.monotonic() - started
                headers = raw_response.get("_response_headers", {})
                self.ledger.finish(
                    request_id,
                    status="success",
                    latency_ms=int(elapsed * 1000),
                    reported_input_tokens=usage_meta[0],
                    reported_output_tokens=usage_meta[1],
                )
                return IntelligenceResponse(
                    content,
                    data,
                    provider.spec.provider,
                    provider.spec.model,
                    reason,
                    elapsed,
                    usage_meta[0],
                    usage_meta[1],
                    dict(headers) if isinstance(headers, Mapping) else {},
                )
            except SemanticProviderError as exc:
                retryable = exc.retryable or exc.error_code == "rate_limit"
                if not retryable or attempt + 1 >= self.max_attempts:
                    if exc.error_code == "rate_limit":
                        self.ledger.set_cooldown(
                            provider.spec.provider, exc.retry_after_seconds or 900
                        )
                    elif _status(exc) == 503:
                        # HTTP 503 is temporary server unavailability, not a daily quota limit.
                        # Use a brief 15s cooldown instead of locking the owner out for 5 minutes.
                        self.ledger.set_cooldown(provider.spec.provider, 15)
                    self.ledger.finish(
                        request_id,
                        status="failed",
                        latency_ms=int((time.monotonic() - started) * 1000),
                        http_status=_status(exc),
                        error_code=exc.error_code,
                    )
                    raise IntelligenceError(
                        str(exc), code=exc.error_code, retryable=retryable
                    ) from exc
                retry_after = exc.retry_after_seconds or min(2**attempt + random.random(), 30)
                if retry_after > 30:
                    self.ledger.set_cooldown(provider.spec.provider, retry_after)
                    self.ledger.finish(
                        request_id,
                        status="failed",
                        latency_ms=int((time.monotonic() - started) * 1000),
                        http_status=_status(exc),
                        error_code=exc.error_code,
                    )
                    raise IntelligenceError(
                        "Provider requested a long wait; request stopped and can be resumed later",
                        code=exc.error_code,
                        retryable=True,
                    ) from exc
                self.sleep(max(0, retry_after))
            except (ValueError, TypeError) as exc:
                if attempt + 1 < self.max_attempts:
                    self.sleep(min(2**attempt, 5))
                    continue
                self.ledger.finish(
                    request_id,
                    status="failed",
                    latency_ms=int((time.monotonic() - started) * 1000),
                    error_code="invalid_structured_response",
                )
                raise IntelligenceError(
                    "Provider response failed local JSON/schema validation after bounded retry",
                    code="invalid_structured_response",
                ) from exc
        raise AssertionError("bounded retry loop ended unexpectedly")

    def _route(self, request: IntelligenceRequest, *, offline: bool) -> tuple[Provider, str]:
        name = "mock" if offline else ""
        provider = self.providers.get(name) if offline else None
        if not offline:
            for candidate_name, spec in MODEL_REGISTRY.items():
                candidate = self.providers.get(candidate_name)
                if (
                    candidate
                    and spec.enabled
                    and spec.free_tier_eligible
                    and candidate.configured()
                    and request.capabilities.issubset(spec.capabilities)
                ):
                    name, provider = candidate_name, candidate
                    break
        if provider is None or not provider.configured():
            raise IntelligenceError(
                "No configured verified free provider supports the requested capability set",
                code="provider_unavailable",
            )
        if not offline:
            spec = provider.spec
            if not spec.enabled or not spec.free_tier_eligible:
                raise IntelligenceError(
                    "No verified eligible free provider is available", code="free_provider_required"
                )
        missing = request.capabilities - provider.spec.capabilities
        if missing:
            raise UnsupportedCapabilityError(
                "Selected provider lacks requested capabilities: "
                f"{', '.join(sorted(item.value for item in missing))}",
                code="unsupported_capability",
            )
        reason = (
            "offline mock explicitly selected"
            if offline
            else f"{name} free-tier allowlist; selected for requested capability set; no fallback"
        )
        return provider, reason


def parse_and_validate(content: str, schema: dict[str, Any] | None) -> dict[str, Any] | list[Any]:
    value = json.loads(content)
    if not isinstance(value, (dict, list)):
        raise ValueError("JSON response must be an object or array")
    if schema:
        _validate_schema(value, schema, "$response")
    return value


def _validate_schema(value: Any, schema: dict[str, Any], path: str) -> None:
    expected = schema.get("type")
    valid = {
        "object": lambda v: isinstance(v, dict),
        "array": lambda v: isinstance(v, list),
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "null": lambda v: v is None,
    }.get(expected)
    if valid and not valid(value):
        raise ValueError(f"{path} must be {expected}")
    if expected == "object":
        required = schema.get("required", [])
        missing = [key for key in required if key not in value]
        if missing:
            raise ValueError(f"{path} missing required properties: {', '.join(missing)}")
        properties = schema.get("properties", {})
        for key, child in properties.items():
            if key in value:
                _validate_schema(value[key], child, f"{path}.{key}")
    if expected == "array" and schema.get("items"):
        for index, item in enumerate(value):
            _validate_schema(item, schema["items"], f"{path}[{index}]")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path} is not an allowed value")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0) or len(value) > schema.get(
            "maxLength", float("inf")
        ):
            raise ValueError(f"{path} length is outside its schema limits")


def _usage(response: dict[str, Any]) -> tuple[int | None, int | None]:
    metadata = response.get("usageMetadata", {})
    if not isinstance(metadata, dict):
        return None, None
    in_tokens = metadata.get("promptTokenCount", metadata.get("prompt_token_count"))
    out_tokens = metadata.get("candidatesTokenCount", metadata.get("completion_tokens"))
    return (
        in_tokens if isinstance(in_tokens, int) else None,
        out_tokens if isinstance(out_tokens, int) else None,
    )


def _status(error: SemanticProviderError) -> int | None:
    status = error.diagnostics.get("http_status")
    return status if isinstance(status, int) else None
