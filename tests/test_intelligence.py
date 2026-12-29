from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from reelstudio.intelligence.config import load_intelligence_client
from reelstudio.intelligence.contracts import (
    Capability,
    IntelligenceError,
    IntelligenceRequest,
    ModelSpec,
    UnsupportedCapabilityError,
)
from reelstudio.intelligence.evaluation import run_evaluation
from reelstudio.intelligence.knowledge import (
    KnowledgeContext,
    require_external_context_consent,
    retrieve_context,
)
from reelstudio.intelligence.prompt_refinement import aggregate_guidance, tasks
from reelstudio.intelligence.providers import GeminiProvider
from reelstudio.intelligence.registry import GEMINI_MODEL_REGISTRY, MODEL_REGISTRY
from reelstudio.intelligence.service import IntelligenceClient, parse_and_validate
from reelstudio.references.semantic_providers import SemanticProviderError


class SequenceProvider:
    def __init__(self, values):
        self.spec = ModelSpec(
            "gemini", "gemini-3.5-flash-lite", frozenset(Capability), True, "test"
        )
        self.values = iter(values)
        self.calls = 0

    def configured(self):
        return True

    def generate(self, request):
        self.calls += 1
        value = next(self.values)
        if isinstance(value, Exception):
            raise value
        return value, {"usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 9}}


def _schema():
    return {
        "type": "object",
        "required": ["line"],
        "properties": {"line": {"type": "string", "minLength": 2}},
    }


def test_gemini_model_specific_allowlist_keeps_stronger_model_opt_in(tmp_path):
    provider = GeminiProvider(model="gemini-3.8-flash", api_key="test-only")
    assert provider.spec is GEMINI_MODEL_REGISTRY["gemini-3.8-flash"]
    assert provider.spec.free_tier_eligible
    assert MODEL_REGISTRY["gemini"].model == "gemini-3.5-flash-lite"
    with pytest.raises(ValueError, match="outside the verified free-tier allowlist"):
        _ = GeminiProvider(model="unlisted-model", api_key="test-only").spec
    client = IntelligenceClient(
        tmp_path, providers={"gemini": provider}, minimum_interval_seconds=0
    )
    routed, _ = client._route(
        IntelligenceRequest("evaluation", "synthetic", capabilities=frozenset(Capability)),
        offline=False,
    )
    assert routed.spec.model == "gemini-3.8-flash"


def test_refinement_tasks_preserve_exact_original_prompt_and_synthetic_scope(tmp_path):
    snapshot = {
        "cases": [
            {
                "case_id": "en-original",
                "exact_user_prompt_sent": "Exact historical prompt.",
            }
        ]
    }
    cases = tasks(snapshot)
    assert len(cases) == 12
    assert cases[0].prompt == "Exact historical prompt."
    assert sum(case.image for case in cases) == 1
    assert sum(case.alternatives for case in cases) > len(cases)
    guidance = aggregate_guidance()
    assert "reference" in guidance
    assert "profile-reference links" in guidance
    assert "exact trait values" in guidance
    assert str(tmp_path) not in guidance


def test_offline_mock_structured_request_is_validated_and_accounted(tmp_path):
    client = IntelligenceClient(tmp_path, minimum_interval_seconds=0)
    result = client.generate(
        IntelligenceRequest("mock", "Write a line", response_schema=_schema()), offline=True
    )
    assert result.provider == "mock"
    assert result.data == {"line": "Mock response (English)"}
    assert client.ledger.summary()["successful"] == 1


def test_structured_response_rejects_missing_fields_and_wrong_types():
    with pytest.raises(ValueError, match="missing required"):
        parse_and_validate('{"other": "x"}', _schema())
    with pytest.raises(ValueError, match="must be string"):
        parse_and_validate('{"line": 3}', _schema())
    with pytest.raises(json.JSONDecodeError):
        parse_and_validate("not json", _schema())


def test_provider_retries_transient_failure_once_and_persists_reported_tokens(tmp_path):
    provider = SequenceProvider(
        [
            SemanticProviderError("temporary", error_code="server_error", retryable=True),
            '{"line":"ok"}',
        ]
    )
    client = IntelligenceClient(
        tmp_path, providers={"gemini": provider}, minimum_interval_seconds=0, sleep=lambda _: None
    )
    response = client.generate(IntelligenceRequest("retry", "x", response_schema=_schema()))
    assert provider.calls == 2
    assert response.data == {"line": "ok"}
    assert client.ledger.summary()["successful"] == 1


def test_rate_limit_retry_is_bounded_and_failure_is_persisted(tmp_path):
    provider = SequenceProvider(
        [
            SemanticProviderError("rate limited", error_code="rate_limit", retry_after_seconds=0),
            SemanticProviderError("rate limited", error_code="rate_limit", retry_after_seconds=0),
        ]
    )
    client = IntelligenceClient(
        tmp_path, providers={"gemini": provider}, minimum_interval_seconds=0, sleep=lambda _: None
    )
    with pytest.raises(IntelligenceError) as error:
        client.generate(IntelligenceRequest("limit", "x"))
    assert error.value.code == "rate_limit"
    assert provider.calls == 2
    assert client.ledger.summary()["failed"] == 1


def test_repeated_http_503_sets_cooldown_before_a_new_reservation(tmp_path):
    provider = SequenceProvider(
        [
            SemanticProviderError(
                "service unavailable",
                error_code="provider_http_503",
                retryable=True,
                diagnostics={"http_status": 503},
            ),
            SemanticProviderError(
                "service unavailable",
                error_code="provider_http_503",
                retryable=True,
                diagnostics={"http_status": 503},
            ),
        ]
    )
    client = IntelligenceClient(
        tmp_path, providers={"gemini": provider}, minimum_interval_seconds=0, sleep=lambda _: None
    )
    request = IntelligenceRequest("small_probe", "Write three short candidates")
    with pytest.raises(IntelligenceError) as error:
        client.generate(request)
    assert error.value.code == "provider_http_503"
    assert provider.calls == 2
    assert client.ledger.summary()["reservations"] == 1
    cooldown_left = client.ledger.cooldown_remaining("gemini")
    assert 1 <= cooldown_left <= 15
    with pytest.raises(IntelligenceError) as cooled:
        client.generate(request)
    assert cooled.value.code == "provider_cooldown"
    assert client.ledger.summary()["reservations"] == 1


def test_local_daily_request_budget_stops_before_provider_call(tmp_path):
    provider = SequenceProvider([('{"line":"ok"}', {})])
    client = IntelligenceClient(
        tmp_path, daily_request_limit=1, providers={"gemini": provider}, minimum_interval_seconds=0
    )
    request = IntelligenceRequest("budget", "x")
    client.generate(request)
    with pytest.raises(IntelligenceError, match="daily request budget"):
        client.generate(request)
    assert provider.calls == 1


def test_unbounded_local_caps_allow_requested_calls_and_output_reservations(tmp_path):
    provider = SequenceProvider(["ok"] * 17)
    client = IntelligenceClient(
        tmp_path,
        daily_request_limit=None,
        daily_estimated_token_limit=None,
        providers={"gemini": provider},
        minimum_interval_seconds=0,
    )
    for index in range(17):
        client.generate(
            IntelligenceRequest(f"request_{index}", "Write a short line", max_output_tokens=2_000)
        )
    assert provider.calls == 17
    assert client.ledger.summary()["reservations"] == 17


def test_router_rejects_unavailable_or_unsupported_capability(tmp_path):
    provider = SequenceProvider([("unused", {})])
    client = IntelligenceClient(
        tmp_path, providers={"gemini": provider}, minimum_interval_seconds=0
    )
    client.providers["gemini"].spec = ModelSpec(
        "gemini", "test", frozenset({Capability.TEXT}), True, "test"
    )
    with pytest.raises(UnsupportedCapabilityError):
        client.generate(
            IntelligenceRequest("visual", "x", capabilities=frozenset({Capability.VISION}))
        )
    assert provider.calls == 0


def test_free_model_config_is_strict(tmp_path):
    source_root = Path(__file__).parents[1]
    shutil.copytree(source_root / "config", tmp_path / "config")
    client = load_intelligence_client(tmp_path)
    assert client.daily_request_limit is None
    assert client.daily_estimated_token_limit is None
    path = tmp_path / "config"
    (path / "intelligence.yaml").write_text(
        (path / "intelligence.yaml")
        .read_text(encoding="utf-8")
        .replace("free_tier_only: true", "free_tier_only: false"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="free-tier"):
        load_intelligence_client(tmp_path)


def test_gemini_adapter_reuses_standard_transport_without_exposing_key(monkeypatch):
    observed = {}

    def fake_post(url, body, *, headers, timeout_seconds):
        observed.update(url=url, body=body, headers=headers, timeout=timeout_seconds)
        return {"candidates": [{"content": {"parts": [{"text": '{"line":"hello"}'}]}}]}

    monkeypatch.setattr("reelstudio.intelligence.providers._post_json", fake_post)
    provider = GeminiProvider(model=MODEL_REGISTRY["gemini"].model, api_key="do-not-print")
    text, _ = provider.generate(
        IntelligenceRequest("test", "prompt", response_schema=_schema(), image_data=b"image")
    )
    assert json.loads(text) == {"line": "hello"}
    assert observed["headers"] == {"x-goog-api-key": "do-not-print"}
    assert observed["body"]["contents"][0]["parts"][1]["inlineData"]["mimeType"] == "image/png"


def test_private_knowledge_context_fails_closed_without_explicit_consent():
    context = KnowledgeContext('{"patterns": []}', 1)
    with pytest.raises(PermissionError):
        require_external_context_consent(context, separately_authorized=False)
    assert require_external_context_consent(context, separately_authorized=True) == context.text


def test_knowledge_retrieval_strips_reference_ids_quotes_and_evidence(monkeypatch, tmp_path):
    def fake_query(root, filters, *, limit):
        return {
            "results": [
                {
                    "supporting_reference_ids": ["private-id"],
                    "profile": {
                        "signature": [
                            {
                                "dimension": "emotion",
                                "attribute": "mood",
                                "value": "wistful",
                                "evidence": "private quote",
                            }
                        ],
                        "shared_features": [],
                    },
                }
            ]
        }

    monkeypatch.setattr("reelstudio.intelligence.knowledge.query_knowledge", fake_query)
    context = retrieve_context(tmp_path, {"emotion": "nostalgia"})
    assert "wistful" in context.text
    assert "private-id" not in context.text
    assert "private quote" not in context.text


def test_synthetic_evaluation_completes_offline_and_resumes(tmp_path):
    client = IntelligenceClient(tmp_path, minimum_interval_seconds=0)
    out = tmp_path / "report"
    report = run_evaluation(client, output_dir=out, offline=True)
    assert report["successes"] == 10
    assert report["private_knowledge_context_included"] is False
    second = run_evaluation(client, output_dir=out, offline=True, resume=True)
    assert second["successes"] == 10
    assert client.ledger.summary()["successful"] == 10
    assert (out / "evaluation.md").is_file()
