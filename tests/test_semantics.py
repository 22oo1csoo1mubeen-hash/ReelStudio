import json
import socket
import ssl
import urllib.error
from email.message import Message
from io import BytesIO

import pytest

from reelstudio.references.semantic_providers import (
    GeminiSemanticAnalyzer,
    GroqSemanticAnalyzer,
    SemanticProviderError,
    SemanticRateLimitError,
    _post_json,
    _result_from_text,
)
from reelstudio.references.semantic_service import _call_with_bounded_retry, run_semantic_analysis
from reelstudio.references.semantics import (
    SemanticAnalysisRequest,
    SemanticAnalysisResult,
    SemanticImage,
    SemanticValidationError,
    validate_semantic_payload,
)
from reelstudio.references.service import scan_references


def sample_payload() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "observations": [
            {
                "dimension": "emotion",
                "attribute": "primary",
                "value": "longing",
                "confidence": "medium",
                "evidence": [
                    {
                        "source": "image",
                        "timestamp_ms": None,
                        "details": "A solitary figure faces away.",
                    }
                ],
            },
            {
                "dimension": "content",
                "attribute": "language",
                "value": None,
                "confidence": "unknown",
                "evidence": [],
            },
            {
                "dimension": "aesthetic",
                "attribute": "primary",
                "value": "muted cinematic",
                "confidence": "low",
                "evidence": [
                    {
                        "source": "image",
                        "timestamp_ms": None,
                        "details": "Muted tones dominate the scene.",
                    }
                ],
            },
        ],
        "relationships": [
            {
                "source_dimension": "emotion",
                "source_attribute": "primary",
                "target_dimension": "aesthetic",
                "target_attribute": "primary",
                "description": "The subdued palette supports the reflective mood.",
                "confidence": "low",
                "evidence": [
                    {
                        "source": "image",
                        "timestamp_ms": None,
                        "details": "Muted tones dominate the scene.",
                    }
                ],
            }
        ],
    }


def test_semantic_payload_keeps_unknowns_and_evidence() -> None:
    result = validate_semantic_payload(sample_payload())

    assert result["observations"][1]["value"] is None
    assert result["observations"][1]["confidence"] == "unknown"
    assert result["relationships"][0]["confidence"] == "low"


@pytest.mark.parametrize(
    ("raw_text", "error_code"),
    [("{invalid", "invalid_semantic_json"), ("{}", "invalid_semantic_schema")],
)
def test_model_response_errors_are_classified(raw_text, error_code) -> None:
    with pytest.raises(SemanticProviderError) as captured:
        _result_from_text(raw_text, "gemini", "test-model", {})

    assert captured.value.error_code == error_code
    assert captured.value.retryable is True
    assert captured.value.diagnostics["exception_type"]


@pytest.mark.parametrize(
    "mutation",
    [
        lambda data: data.update(schema_version="99"),
        lambda data: data["observations"][0].update(attribute="invented"),
        lambda data: data["observations"][0].update(confidence="0.97"),
        lambda data: data["observations"][0].update(evidence=[]),
        lambda data: data["relationships"][0].update(evidence=[]),
        lambda data: data["relationships"][0].update(target_attribute="visual_style"),
        lambda data: data["relationships"][0].update(source_dimension=[]),
        lambda data: data["observations"][0]["evidence"][0].update(source=[]),
    ],
)
def test_semantic_payload_rejects_unsupported_or_unsupported_by_evidence(mutation) -> None:
    data = sample_payload()
    mutation(data)

    with pytest.raises(SemanticValidationError):
        validate_semantic_payload(data)


def test_gemini_requires_key_without_network(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(
        "reelstudio.references.semantic_providers.find_project_root", lambda: tmp_path
    )

    with pytest.raises(SemanticProviderError, match="GEMINI_API_KEY"):
        GeminiSemanticAnalyzer()


def test_gemini_provider_parses_mocked_structured_response(monkeypatch) -> None:
    request_body = {}

    def mock_post(url, body, **kwargs):
        request_body.update(body)
        return {
            "candidates": [{"content": {"parts": [{"text": json.dumps(sample_payload())}]}}],
            "usageMetadata": {"promptTokenCount": 321, "candidatesTokenCount": 123},
            "_response_headers": {"x-ratelimit-remaining-requests": "4"},
        }

    monkeypatch.setattr("reelstudio.references.semantic_providers._post_json", mock_post)
    analyzer = GeminiSemanticAnalyzer(api_key="test-only", model="test-model")
    request = SemanticAnalysisRequest(
        reference_id="ref_synthetic",
        source_sha256="0" * 64,
        media_type="image",
        images=(),
        technical_observations={},
        visual_observations={},
        motion_observations={},
        manual_annotations={"private_note": "LOCAL_ONLY_SHOULD_NOT_LEAVE_DEVICE"},
    )

    result = analyzer.analyze(request)

    assert result.external_services_used is True
    assert result.model == "test-model"
    assert result.usage == {
        "input_tokens": 321,
        "output_tokens": 123,
        "rate_limit_headers": {"x-ratelimit-remaining-requests": "4"},
    }
    assert result.observations[0]["value"] == "longing"
    prompt = request_body["contents"][0]["parts"][0]["text"]
    assert "LOCAL_ONLY_SHOULD_NOT_LEAVE_DEVICE" not in prompt


def test_gemini_content_block_is_not_misclassified_as_network_error(monkeypatch) -> None:
    monkeypatch.setattr(
        "reelstudio.references.semantic_providers._post_json",
        lambda *args, **kwargs: {"promptFeedback": {"blockReason": "SAFETY"}},
    )
    analyzer = GeminiSemanticAnalyzer(api_key="test-only", model="test-model")
    request = SemanticAnalysisRequest(
        reference_id="ref_synthetic",
        source_sha256="0" * 64,
        media_type="image",
        images=(),
        technical_observations={},
        visual_observations={},
        motion_observations={},
        manual_annotations={},
    )

    with pytest.raises(SemanticProviderError) as captured:
        analyzer.analyze(request)

    assert captured.value.error_code == "provider_content_blocked"
    assert captured.value.diagnostics == {"block_reason": "SAFETY"}


def test_groq_provider_sends_at_most_three_images_and_parses_mock(monkeypatch) -> None:
    calls = []

    def mock_post(url, body, **kwargs):
        calls.append((url, body))
        return {
            "choices": [{"message": {"content": json.dumps(sample_payload())}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 40},
        }

    monkeypatch.setattr("reelstudio.references.semantic_providers._post_json", mock_post)
    analyzer = GroqSemanticAnalyzer(api_key="test-only")
    request = SemanticAnalysisRequest(
        reference_id="ref_synthetic",
        source_sha256="0" * 64,
        media_type="video",
        images=tuple(
            SemanticImage(b"synthetic", "image/jpeg", index, f"frame {index}") for index in range(5)
        ),
        technical_observations={},
        visual_observations={},
        motion_observations={},
        manual_annotations={},
    )

    result = analyzer.analyze(request)

    assert len(calls[0][1]["messages"][0]["content"]) == 4
    assert calls[0][1]["response_format"] == {"type": "json_object"}
    assert result.usage == {"input_tokens": 100, "output_tokens": 40}


def test_rate_limit_retry_waits_for_bounded_retry_after(monkeypatch) -> None:
    sleeps = []

    class ThrottledAnalyzer:
        def __init__(self):
            self.calls = 0

        def analyze(self, request):
            self.calls += 1
            if self.calls == 1:
                raise SemanticRateLimitError("rate limited", retry_after_seconds=0.25)
            return "accepted"

    analyzer = ThrottledAnalyzer()
    monkeypatch.setattr("reelstudio.references.semantic_service.time.sleep", sleeps.append)

    result = _call_with_bounded_retry(analyzer, object(), lambda: True)

    assert result == "accepted"
    assert analyzer.calls == 2
    assert sleeps == [0.25]


def test_rate_limit_without_safe_retry_window_stops(monkeypatch) -> None:
    sleeps = []

    class ThrottledAnalyzer:
        provider_name = "test"
        model_name = "test-model"

        def analyze(self, request):
            raise SemanticRateLimitError("quota reached", retry_after_seconds=120)

    monkeypatch.setattr("reelstudio.references.semantic_service.time.sleep", sleeps.append)

    with pytest.raises(SemanticRateLimitError):
        _call_with_bounded_retry(ThrottledAnalyzer(), object(), lambda: True)

    assert sleeps == []


def test_transient_provider_failures_use_exponential_backoff(monkeypatch) -> None:
    sleeps = []

    class IntermittentAnalyzer:
        provider_name = "test"
        model_name = "test-model"

        def __init__(self):
            self.calls = 0

        def analyze(self, request):
            self.calls += 1
            if self.calls < 3:
                raise SemanticProviderError(
                    "temporary provider failure",
                    error_code="provider_http_503",
                    retryable=True,
                )
            return "accepted"

    analyzer = IntermittentAnalyzer()
    monkeypatch.setattr("reelstudio.references.semantic_service.time.sleep", sleeps.append)

    result = _call_with_bounded_retry(analyzer, object(), lambda: True)

    assert result == "accepted"
    assert analyzer.calls == 3
    assert sleeps == [2.0, 4.0]


@pytest.mark.parametrize(
    ("reason", "error_code", "retryable"),
    [
        (PermissionError(13, "blocked"), "network_permission_denied", False),
        (socket.gaierror(-2, "dns"), "dns_resolution_failed", True),
        (ssl.SSLCertVerificationError("certificate"), "tls_certificate_error", False),
        (TimeoutError("timed out"), "request_timeout", True),
        (ConnectionRefusedError(10061, "refused"), "connection_refused", True),
        (ConnectionResetError(10054, "reset"), "connection_reset", True),
    ],
)
def test_url_error_classifies_underlying_network_reason(
    monkeypatch, reason, error_code, retryable
) -> None:
    def denied(*args, **kwargs):
        raise urllib.error.URLError(reason)

    monkeypatch.setattr("urllib.request.urlopen", denied)

    with pytest.raises(SemanticProviderError) as captured:
        _post_json("https://example.invalid", {}, headers={}, timeout_seconds=1)

    assert captured.value.error_code == error_code
    assert captured.value.retryable is retryable
    assert captured.value.diagnostics["exception_type"] == type(reason).__name__


@pytest.mark.parametrize(
    ("status", "error_code", "retryable"),
    [(400, "provider_http_400", False), (503, "provider_http_503", True)],
)
def test_http_errors_keep_status_retry_policy_and_safe_headers(
    monkeypatch, status, error_code, retryable
) -> None:
    headers = Message()
    headers["Retry-After"] = "3"
    headers["X-RateLimit-Remaining-Requests"] = "7"
    headers["Set-Cookie"] = "must-not-be-captured"

    def unavailable(*args, **kwargs):
        raise urllib.error.HTTPError(
            "https://example.invalid", status, "Unavailable", headers, BytesIO(b"secret body")
        )

    monkeypatch.setattr("urllib.request.urlopen", unavailable)

    with pytest.raises(SemanticProviderError) as captured:
        _post_json("https://example.invalid", {}, headers={}, timeout_seconds=1)

    assert captured.value.error_code == error_code
    assert captured.value.retryable is retryable
    assert captured.value.diagnostics["http_status"] == status
    assert captured.value.response_headers == {
        "retry-after": "3",
        "x-ratelimit-remaining-requests": "7",
    }
    assert captured.value.retry_after_seconds == 3


def test_http_429_is_classified_as_rate_limit_with_retry_after(monkeypatch) -> None:
    headers = Message()
    headers["Retry-After"] = "4"

    def throttled(*args, **kwargs):
        raise urllib.error.HTTPError(
            "https://example.invalid", 429, "Too Many Requests", headers, BytesIO(b"private")
        )

    monkeypatch.setattr("urllib.request.urlopen", throttled)

    with pytest.raises(SemanticRateLimitError) as captured:
        _post_json("https://example.invalid", {}, headers={}, timeout_seconds=1)

    assert captured.value.retry_after_seconds == 4
    assert captured.value.response_headers == {"retry-after": "4"}


def test_non_retryable_provider_error_is_not_repeated(monkeypatch) -> None:
    class InvalidRequestAnalyzer:
        provider_name = "test"
        model_name = "test-model"

        def __init__(self):
            self.calls = 0

        def analyze(self, request):
            self.calls += 1
            raise SemanticProviderError("invalid request", error_code="provider_http_400")

    analyzer = InvalidRequestAnalyzer()

    with pytest.raises(SemanticProviderError):
        _call_with_bounded_retry(analyzer, object(), lambda: True)

    assert analyzer.calls == 1


def test_semantic_service_persists_cache_and_manual_corrections(tmp_path, synthetic_png) -> None:
    source = tmp_path / "references" / "images" / "synthetic.png"
    synthetic_png(source)
    scan_references(tmp_path)

    class LocalMockAnalyzer:
        provider_name = "synthetic"
        model_name = "mock-v1"
        external_services_used = False
        max_images = 5

        def __init__(self):
            self.calls = 0

        def analyze(self, request):
            self.calls += 1
            payload = sample_payload()
            return SemanticAnalysisResult(
                observations=tuple(payload["observations"]),
                relationships=tuple(payload["relationships"]),
                provider=self.provider_name,
                model=self.model_name,
                external_services_used=False,
                usage={},
            )

    from reelstudio.references.annotations import annotate_reference
    from reelstudio.references.discovery import sha256_file

    reference_id = f"ref_{sha256_file(source)}"
    annotate_reference(tmp_path, reference_id, {"category": "poetry"})
    analyzer = LocalMockAnalyzer()
    first = run_semantic_analysis(tmp_path, analyzer, daily_request_budget=2)
    second = run_semantic_analysis(tmp_path, analyzer, daily_request_budget=2)

    from reelstudio.references.semantic_service import _get_semantic_record

    record = _get_semantic_record(tmp_path, reference_id)
    assert first.partial_count == 1
    assert first.attempted_count == 1
    assert second.cached_count == 1
    assert second.attempted_count == 0
    assert analyzer.calls == 1
    assert record["corrections"]["category"] == "poetry"
