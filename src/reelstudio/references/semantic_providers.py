"""Optional multimodal semantic provider adapters; imports use the Python standard library."""

from __future__ import annotations

import base64
import json
import os
import socket
import ssl
import urllib.error
import urllib.request
from collections.abc import Mapping
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from reelstudio.paths import find_project_root
from reelstudio.references.semantics import (
    DIMENSION_FIELDS,
    SEMANTIC_SCHEMA_VERSION,
    SemanticAnalysisRequest,
    SemanticAnalysisResult,
    SemanticImage,
    SemanticValidationError,
    validate_semantic_payload,
)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GROQ_MODEL = "qwen/qwen3.8-27b"
DEFAULT_OLLAMA_MODEL = "qwen2.5vl:3b"
DEFAULT_GEMINI_TIMEOUT_SECONDS = 300
DEFAULT_GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_GROQ_ENDPOINT = "https://api.groq.com/openai/v1"
DEFAULT_OLLAMA_ENDPOINT = "http://127.0.0.1:11434"


def _get_api_key(name: str) -> str | None:
    """Read a provider key from the process environment or ignored project .env.local."""
    value = os.environ.get(name)
    if value:
        return value
    try:
        env_path = find_project_root() / ".env.local"
        for line in env_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, raw_value = stripped.split("=", 1)
            if key.strip() != name:
                continue
            secret = raw_value.strip()
            if len(secret) >= 2 and secret[0] == secret[-1] and secret[0] in "\"'":
                secret = secret[1:-1]
            return secret or None
    except OSError:
        return None
    return None


class SemanticProviderError(RuntimeError):
    """Provider call or response failed safely."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "provider_error",
        retryable: bool = False,
        retry_after_seconds: float | None = None,
        response_headers: Mapping[str, str] | None = None,
        diagnostics: Mapping[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds
        self.response_headers = dict(response_headers or {})
        self.diagnostics = dict(diagnostics or {})


class SemanticRateLimitError(SemanticProviderError):
    """Provider rejected a request due to quota or rate limits."""

    def __init__(
        self,
        message: str,
        retry_after_seconds: float | None = None,
        *,
        response_headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="rate_limit",
            response_headers=response_headers,
            diagnostics={"http_status": 429},
        )
        self.retry_after_seconds = retry_after_seconds


class LocalRequestBudgetError(SemanticProviderError):
    """The configured local request budget has been consumed."""


class GeminiSemanticAnalyzer:
    provider_name = "gemini"
    external_services_used = True

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = DEFAULT_GEMINI_MODEL,
        endpoint: str = DEFAULT_GEMINI_ENDPOINT,
        timeout_seconds: float = DEFAULT_GEMINI_TIMEOUT_SECONDS,
    ) -> None:
        self.api_key = api_key or _get_api_key("GEMINI_API_KEY")
        if not self.api_key:
            raise SemanticProviderError(
                "Set GEMINI_API_KEY in the process environment or ReelStudio .env.local"
            )
        self.model_name = model
        self.endpoint = endpoint.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def analyze(self, request: SemanticAnalysisRequest) -> SemanticAnalysisResult:
        content_parts: list[dict[str, object]] = [{"text": _prompt(request)}]
        content_parts.extend(_gemini_image_part(image) for image in request.images)
        body = {
            "contents": [{"role": "user", "parts": content_parts}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": _provider_schema(),
                "temperature": 0.1,
                "maxOutputTokens": 4096,
            },
        }
        response = _post_json(
            f"{self.endpoint}/models/{self.model_name}:generateContent",
            body,
            headers={"x-goog-api-key": self.api_key},
            timeout_seconds=self.timeout_seconds,
        )
        candidates = response.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            prompt_feedback = response.get("promptFeedback", {})
            block_reason = (
                prompt_feedback.get("blockReason") if isinstance(prompt_feedback, Mapping) else None
            )
            if isinstance(block_reason, str) and block_reason:
                raise SemanticProviderError(
                    "Gemini blocked the response before generating content",
                    error_code="provider_content_blocked",
                    diagnostics={"block_reason": block_reason},
                )
            raise SemanticProviderError(
                "Gemini returned no candidate content",
                error_code="provider_empty_response",
                retryable=True,
            )
        candidate = candidates[0]
        if not isinstance(candidate, Mapping):
            raise SemanticProviderError(
                "Gemini returned an invalid candidate structure",
                error_code="provider_invalid_response",
                retryable=True,
            )
        content = candidate.get("content", {})
        parts = content.get("parts", []) if isinstance(content, Mapping) else []
        text_parts = [part.get("text", "") for part in parts if isinstance(part, Mapping)]
        raw_text = "".join(part for part in text_parts if isinstance(part, str)).strip()
        if not raw_text:
            finish_reason = candidate.get("finishReason")
            if isinstance(finish_reason, str) and finish_reason in {
                "SAFETY",
                "PROHIBITED_CONTENT",
                "RECITATION",
                "BLOCKLIST",
            }:
                raise SemanticProviderError(
                    "Gemini stopped generation for a content policy reason",
                    error_code="provider_content_blocked",
                    diagnostics={"finish_reason": finish_reason},
                )
            raise SemanticProviderError(
                "Gemini returned no text content",
                error_code="provider_empty_response",
                retryable=finish_reason is None or finish_reason == "MAX_TOKENS",
                diagnostics={"finish_reason": finish_reason}
                if isinstance(finish_reason, str)
                else {},
            )
        return _result_from_text(raw_text, self.provider_name, self.model_name, response)


class GroqSemanticAnalyzer:
    """Groq vision adapter using JSON mode and local strict schema validation."""

    provider_name = "groq"
    external_services_used = True
    max_images = 3

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = DEFAULT_GROQ_MODEL,
        endpoint: str = DEFAULT_GROQ_ENDPOINT,
        timeout_seconds: float = 90,
    ) -> None:
        self.api_key = api_key or _get_api_key("GROQ_API_KEY")
        if not self.api_key:
            raise SemanticProviderError(
                "Set GROQ_API_KEY in the process environment or ReelStudio .env.local"
            )
        self.model_name = model
        self.endpoint = endpoint.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def analyze(self, request: SemanticAnalysisRequest) -> SemanticAnalysisResult:
        message_parts: list[dict[str, object]] = [{"type": "text", "text": _prompt(request)}]
        for image in request.images[: self.max_images]:
            data = base64.b64encode(image.data).decode("ascii")
            message_parts.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{image.mime_type};base64,{data}"},
                }
            )
        body = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": message_parts}],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "max_completion_tokens": 4096,
            "stream": False,
        }
        response = _post_json(
            f"{self.endpoint}/chat/completions",
            body,
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout_seconds=self.timeout_seconds,
        )
        choices = response.get("choices")
        if not isinstance(choices, list) or not choices:
            raise SemanticProviderError("Groq returned no completion choice")
        message = choices[0].get("message", {})
        raw_text = message.get("content") if isinstance(message, Mapping) else None
        if not isinstance(raw_text, str):
            raise SemanticProviderError("Groq returned no completion content")
        return _result_from_text(raw_text, self.provider_name, self.model_name, response)


class OllamaSemanticAnalyzer:
    """Local Ollama adapter. It sends frames to localhost only."""

    provider_name = "ollama"
    external_services_used = False

    def __init__(
        self,
        *,
        model: str = DEFAULT_OLLAMA_MODEL,
        endpoint: str = DEFAULT_OLLAMA_ENDPOINT,
        timeout_seconds: float = 300,
    ) -> None:
        self.model_name = model
        self.endpoint = endpoint.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def analyze(self, request: SemanticAnalysisRequest) -> SemanticAnalysisResult:
        message: dict[str, object] = {
            "role": "user",
            "content": _prompt(request, include_local_annotations=True),
            "images": [base64.b64encode(image.data).decode("ascii") for image in request.images],
        }
        body = {
            "model": self.model_name,
            "stream": False,
            "format": _provider_schema(),
            "messages": [message],
            "options": {"temperature": 0.1},
        }
        response = _post_json(
            f"{self.endpoint}/api/chat",
            body,
            headers={},
            timeout_seconds=self.timeout_seconds,
        )
        message_response = response.get("message", {})
        raw_text = (
            message_response.get("content") if isinstance(message_response, Mapping) else None
        )
        if not isinstance(raw_text, str):
            raise SemanticProviderError("Ollama returned no message content")
        return _result_from_text(raw_text, self.provider_name, self.model_name, response)


def _prompt(request: SemanticAnalysisRequest, *, include_local_annotations: bool = False) -> str:
    technical_keys = {
        "width",
        "height",
        "duration_seconds",
        "frame_rate",
        "frame_rate_num",
        "frame_rate_den",
    }
    technical = {
        key: value for key, value in request.technical_observations.items() if key in technical_keys
    }
    motion = {
        key: request.motion_observations[key]
        for key in ("classification", "confidence", "sample_timestamps_ms")
        if key in request.motion_observations
    }
    context = {
        "media_type": request.media_type,
        "frame_labels": [
            {"label": image.label, "timestamp_ms": image.timestamp_ms} for image in request.images
        ],
        "technical_context": technical,
        "existing_motion_context": motion,
    }
    if include_local_annotations and request.manual_annotations:
        context["human_annotations"] = request.manual_annotations
    allowed_pairs = json.dumps(
        {key: sorted(fields) for key, fields in DIMENSION_FIELDS.items()}, separators=(",", ":")
    )
    return (
        "Analyze the attached private creative reference for generalizable inspiration only. "
        "Do not propose copying its wording, creator, watermark, branding, or exact design. "
        "Return only JSON matching the supplied schema. Describe what is visible; do not infer "
        "unshown motion, intent, audience identity, or causal effectiveness. Unknown or unreadable "
        "fields must have value null and confidence 'unknown'. For each non-null observation, "
        "include evidence describing visible cues and the image or timestamp. Do not call your "
        "confidence calibrated accuracy. Include a verbatim visible_text value only when legible; "
        "it will remain private and must not be used as a production quote library. Create a "
        "creative relationship only when both sides and their co-occurrence are visibly supported. "
        "Use English for descriptions, preserve detected source language/script, and do not invent "
        "Hindi or Hinglish text. Distinguish script from language; Roman script can contain Hindi "
        "or Hinglish. Video frames are in temporal order. A still image has no motion evidence. "
        "Allowed dimension/attribute pairs: "
        f"{allowed_pairs}. "
        f"Prompt context: {json.dumps(context, ensure_ascii=False, separators=(',', ':'))}"
    )


def _gemini_image_part(image: SemanticImage) -> dict[str, object]:
    return {
        "inlineData": {
            "mimeType": image.mime_type,
            "data": base64.b64encode(image.data).decode("ascii"),
        }
    }


def _provider_schema() -> dict[str, object]:
    observation = {
        "type": "object",
        "properties": {
            "dimension": {"type": "string", "enum": list(DIMENSION_FIELDS)},
            "attribute": {"type": "string"},
            "value": {
                "anyOf": [
                    {"type": "string"},
                    {"type": "number"},
                    {"type": "boolean"},
                    {"type": "array", "items": {"type": "string"}},
                    {"type": "null"},
                ]
            },
            "confidence": {
                "type": "string",
                "enum": ["high", "medium", "low", "unknown"],
            },
            "evidence": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "source": {
                            "type": "string",
                            "enum": ["image", "video_frame", "technical", "manual"],
                        },
                        "timestamp_ms": {"type": ["integer", "null"]},
                        "details": {"type": "string"},
                    },
                    "required": ["source", "timestamp_ms", "details"],
                },
            },
        },
        "required": ["dimension", "attribute", "value", "confidence", "evidence"],
    }
    relationship = {
        "type": "object",
        "properties": {
            "source_dimension": {"type": "string", "enum": list(DIMENSION_FIELDS)},
            "source_attribute": {"type": "string"},
            "target_dimension": {"type": "string", "enum": list(DIMENSION_FIELDS)},
            "target_attribute": {"type": "string"},
            "description": {"type": "string"},
            "confidence": {
                "type": "string",
                "enum": ["high", "medium", "low", "unknown"],
            },
            "evidence": observation["properties"]["evidence"],
        },
        "required": [
            "source_dimension",
            "source_attribute",
            "target_dimension",
            "target_attribute",
            "description",
            "confidence",
            "evidence",
        ],
    }
    return {
        "type": "object",
        "properties": {
            "schema_version": {"type": "string", "enum": [SEMANTIC_SCHEMA_VERSION]},
            "observations": {"type": "array", "items": observation},
            "relationships": {"type": "array", "items": relationship},
        },
        "required": ["schema_version", "observations", "relationships"],
    }


def _result_from_text(
    raw_text: str,
    provider: str,
    model: str,
    response: Mapping[str, object],
) -> SemanticAnalysisResult:
    try:
        decoded = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise SemanticProviderError(
            "Provider returned invalid semantic JSON",
            error_code="invalid_semantic_json",
            retryable=True,
            diagnostics={
                "exception_type": type(exc).__name__,
                "line": exc.lineno,
                "column": exc.colno,
            },
        ) from exc
    try:
        payload = validate_semantic_payload(decoded)
    except SemanticValidationError as exc:
        raise SemanticProviderError(
            "Provider returned a semantic response that failed schema validation",
            error_code="invalid_semantic_schema",
            retryable=True,
            diagnostics={"exception_type": type(exc).__name__},
        ) from exc
    usage_raw = response.get(
        "usageMetadata", response.get("usage", response.get("prompt_eval_count", {}))
    )
    usage: dict[str, object] = {}
    if isinstance(usage_raw, Mapping):
        for source, target in (
            ("promptTokenCount", "input_tokens"),
            ("candidatesTokenCount", "output_tokens"),
            ("prompt_tokens", "input_tokens"),
            ("completion_tokens", "output_tokens"),
            ("prompt_eval_count", "input_tokens"),
            ("eval_count", "output_tokens"),
        ):
            number = usage_raw.get(source)
            if isinstance(number, int) and not isinstance(number, bool) and number >= 0:
                usage[target] = number
    rate_headers = response.get("_response_headers")
    if isinstance(rate_headers, Mapping):
        allowed_headers = {
            "retry-after",
            "x-ratelimit-limit-requests",
            "x-ratelimit-remaining-requests",
            "x-ratelimit-reset-requests",
            "x-ratelimit-limit-tokens",
            "x-ratelimit-remaining-tokens",
            "x-ratelimit-reset-tokens",
            "x-ratelimit-limit",
            "x-ratelimit-remaining",
            "x-ratelimit-reset",
        }
        captured = {
            str(name): str(value)
            for name, value in rate_headers.items()
            if str(name).lower() in allowed_headers and isinstance(value, (str, int, float))
        }
        if captured:
            usage["rate_limit_headers"] = captured
    return SemanticAnalysisResult(
        observations=tuple(payload["observations"]),
        relationships=tuple(payload["relationships"]),
        provider=provider,
        model=model,
        external_services_used=provider in {"gemini", "groq"},
        usage=usage,
    )


def _post_json(
    url: str,
    body: Mapping[str, object],
    *,
    headers: Mapping[str, str],
    timeout_seconds: float,
) -> dict[str, object]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            value = json.loads(response.read().decode("utf-8"))
            if isinstance(value, dict):
                safe_header_names = {
                    "retry-after",
                    "x-ratelimit-limit-requests",
                    "x-ratelimit-remaining-requests",
                    "x-ratelimit-reset-requests",
                    "x-ratelimit-limit-tokens",
                    "x-ratelimit-remaining-tokens",
                    "x-ratelimit-reset-tokens",
                    "x-ratelimit-limit",
                    "x-ratelimit-remaining",
                    "x-ratelimit-reset",
                }
                safe_headers = {
                    name.lower(): response.headers.get(name)
                    for name in safe_header_names
                    if response.headers.get(name) is not None
                }
                if safe_headers:
                    value["_response_headers"] = safe_headers
    except urllib.error.HTTPError as exc:
        response_headers = _safe_rate_limit_headers(exc.headers)
        if exc.code == 429:
            seconds = _retry_after_seconds(exc.headers.get("Retry-After"))
            raise SemanticRateLimitError(
                "Semantic provider quota or rate limit reached",
                seconds,
                response_headers=response_headers,
            ) from exc
        # Never include provider body: it can contain prompts, private content, or credentials.
        retry_after = _retry_after_seconds(exc.headers.get("Retry-After"))
        retryable = exc.code >= 500
        raise SemanticProviderError(
            f"Semantic provider returned HTTP {exc.code}",
            error_code=f"provider_http_{exc.code}",
            retryable=retryable,
            retry_after_seconds=retry_after,
            response_headers=response_headers,
            diagnostics={"http_status": exc.code},
        ) from exc
    except TimeoutError as exc:
        raise SemanticProviderError(
            "Semantic provider response timed out",
            error_code="request_timeout",
            retryable=True,
            diagnostics={"exception_type": type(exc).__name__},
        ) from exc
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (TimeoutError, socket.timeout)):
            raise SemanticProviderError(
                "Semantic provider response timed out",
                error_code="request_timeout",
                retryable=True,
                diagnostics=_safe_exception_diagnostics(reason),
            ) from exc
        error_code, retryable = _network_failure_classification(reason)
        raise SemanticProviderError(
            "Semantic provider could not be reached",
            error_code=error_code,
            retryable=retryable,
            diagnostics=_safe_exception_diagnostics(reason),
        ) from exc
    except ssl.SSLCertVerificationError as exc:
        raise SemanticProviderError(
            "Semantic provider TLS certificate verification failed",
            error_code="tls_certificate_error",
            diagnostics=_safe_exception_diagnostics(exc),
        ) from exc
    except ssl.SSLError as exc:
        raise SemanticProviderError(
            "Semantic provider TLS negotiation failed",
            error_code="tls_protocol_error",
            diagnostics=_safe_exception_diagnostics(exc),
        ) from exc
    except OSError as exc:
        raise SemanticProviderError(
            "Semantic provider network operation failed",
            error_code=_network_failure_classification(exc)[0],
            retryable=_network_failure_classification(exc)[1],
            diagnostics=_safe_exception_diagnostics(exc),
        ) from exc
    except json.JSONDecodeError as exc:
        raise SemanticProviderError(
            "Semantic provider returned invalid response JSON",
            error_code="provider_invalid_json",
            retryable=True,
            diagnostics={
                "exception_type": type(exc).__name__,
                "line": exc.lineno,
                "column": exc.colno,
            },
        ) from exc
    if not isinstance(value, dict):
        raise SemanticProviderError(
            "Semantic provider response must be a JSON object",
            error_code="provider_invalid_response",
            retryable=True,
        )
    return value


def _retry_after_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            retry_time = parsedate_to_datetime(value)
            return max(0.0, (retry_time - datetime.now(UTC)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


def _safe_rate_limit_headers(headers: object) -> dict[str, str]:
    allowed = {
        "retry-after",
        "x-ratelimit-limit-requests",
        "x-ratelimit-remaining-requests",
        "x-ratelimit-reset-requests",
        "x-ratelimit-limit-tokens",
        "x-ratelimit-remaining-tokens",
        "x-ratelimit-reset-tokens",
        "x-ratelimit-limit",
        "x-ratelimit-remaining",
        "x-ratelimit-reset",
    }
    if headers is None or not hasattr(headers, "items"):
        return {}
    return {
        str(name).lower(): str(value)
        for name, value in headers.items()
        if str(name).lower() in allowed and isinstance(value, (str, int, float))
    }


def _safe_exception_diagnostics(error: object) -> dict[str, object]:
    """Return exception type and numeric socket codes without logging messages or URLs."""
    details: dict[str, object] = {"exception_type": type(error).__name__}
    for attribute in ("errno", "winerror"):
        value = getattr(error, attribute, None)
        if isinstance(value, int) and not isinstance(value, bool):
            details[attribute] = value
    return details


def _network_failure_classification(error: object) -> tuple[str, bool]:
    if isinstance(error, PermissionError):
        return "network_permission_denied", False
    if isinstance(error, socket.gaierror):
        return "dns_resolution_failed", True
    if isinstance(error, ssl.SSLCertVerificationError):
        return "tls_certificate_error", False
    if isinstance(error, ssl.SSLError):
        return "tls_protocol_error", False
    if isinstance(error, (TimeoutError, socket.timeout)):
        return "request_timeout", True
    if isinstance(error, ConnectionRefusedError):
        return "connection_refused", True
    if isinstance(error, ConnectionResetError):
        return "connection_reset", True
    if isinstance(error, OSError):
        return "network_os_error", True
    return "network_unavailable", True
