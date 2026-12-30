from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from reelstudio.creativity.calibration import load_examples, select_examples
from reelstudio.creativity.engine import ContentGenerationEngine, ContentGenerationError
from reelstudio.creativity.gallery import write_gallery
from reelstudio.creativity.integrity import batch_similarity, check_candidate, detect_script
from reelstudio.creativity.knowledge import format_sanitized_context
from reelstudio.creativity.models import ContentCandidate, ContentRequest, ContentValidationError
from reelstudio.creativity.prompts import PROMPT_VERSION, SYSTEM_INSTRUCTION, build_prompt
from reelstudio.creativity.store import ContentStore
from reelstudio.intelligence.contracts import IntelligenceResponse
from reelstudio.intelligence.usage import UsageLedger, _pacific_quota_day
from reelstudio.typography.fonts import FontCatalog


class FakeClient:
    def __init__(
        self, payload: dict[str, object] | None = None, error: Exception | None = None
    ) -> None:
        self.payload = payload or {
            "candidates": [candidate("The bus was late, so we shared the last orange.")]
        }
        self.error = error
        self.requests = []

    def generate(self, request, **kwargs):
        self.requests.append((request, kwargs))
        if self.error:
            raise self.error
        return IntelligenceResponse(
            "{}", self.payload, "gemini", "gemini-3.5-flash-lite", "test", 1.25, 100, 40, {}
        )


def candidate(text: str, language: str = "English") -> dict[str, object]:
    return {
        "display_text": text,
        "language": language,
        "primary_category": "friendship",
        "secondary_categories": [],
        "emotional_tone": "warm",
        "format": "one-line",
        "creative_intent": "Show closeness through an ordinary moment.",
        "audience_hint": "People who value everyday friendship",
    }


def test_request_validation_and_extensible_category() -> None:
    assert (
        ContentRequest(language="Hindi", category="a new category", count=2).category
        == "a new category"
    )
    with pytest.raises(ContentValidationError):
        ContentRequest(language="French")  # type: ignore[arg-type]
    with pytest.raises(ContentValidationError):
        ContentRequest(count=19)
    assert ContentRequest(language="Hindi").output_script == "Latin"
    with pytest.raises(ContentValidationError, match="Latin script"):
        ContentRequest(language="Hindi", output_script="Devanagari")  # type: ignore[arg-type]


def test_script_detection_and_language_integrity() -> None:
    assert detect_script("घर की बात") == "devanagari"
    assert detect_script("chai aur coffee") == "latin"
    assert detect_script("chai और कॉफ़ी") == "mixed"
    devangari = check_candidate(
        "बारिश थम गई।", "Hindi", minimum_words=None, maximum_words=None, reference_hashes=set()
    )
    assert not devangari.accepted
    assert "production_text_requires_latin_script" in devangari.rejection_reasons
    assert check_candidate(
        "Kuch log zindagi mein sukoon bankar aate hain.",
        "Hindi",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
    ).accepted


def test_hinglish_requires_hindi_when_only_latin_script_is_used() -> None:
    english = check_candidate(
        "Adulting is just checking your bank balance.",
        "Hinglish",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
    )
    assert not english.accepted
    assert "hinglish_english_only" in english.rejection_reasons
    roman_hindi_as_hinglish = check_candidate(
        "Tumse baat karke din ka shor kam ho jata hai.",
        "Hinglish",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
    )
    assert not roman_hindi_as_hinglish.accepted
    assert "hinglish_roman_hindi_only" in roman_hindi_as_hinglish.rejection_reasons
    hinglish = check_candidate(
        "Kuch friendships mein daily baat karna zaroori nahi hota.",
        "Hinglish",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
    )
    assert hinglish.accepted
    assert not check_candidate(
        "कुछ people feel sukoon.",
        "Hinglish",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
    ).accepted


def test_historical_english_only_hinglish_candidate_is_reclassified(tmp_path: Path) -> None:
    store = ContentStore(tmp_path)
    store.start("old-run", "2026-12-22T00:00:00Z", "phase10-eval:live:v4:hinglish", {})
    item = ContentCandidate(
        candidate_id="old-candidate",
        display_text="Adulting is just checking your bank balance.",
        language="Hinglish",
        script="latin",
        primary_category="humor",
        secondary_categories=(),
        emotional_tone="playful",
        format="one-line",
        creative_intent="A comic observation.",
        audience_hint="People recognize the situation.",
        reading_time_seconds=2,
        knowledge_context=(),
        provider="gemini",
        model="gemini-3.5-flash-lite",
        prompt_version="phase10-content-v4",
        generated_at="2026-12-22T00:00:00Z",
        validation_status="usable",
        run_id="old-run",
    )
    store.save_candidate(item, status="usable")
    result = store.revalidate_hinglish_language()
    assert result["checked"] == 1
    assert result["reclassified_rejected"] == 1
    checked = store.candidates()[0]
    assert checked["record_status"] == "rejected"
    assert "hinglish_english_only" in checked["rejection_reasons"]


def test_historical_mixed_hinglish_false_rejection_is_restored(tmp_path: Path) -> None:
    store = ContentStore(tmp_path)
    store.start("old-run", "2026-12-22T00:00:00Z", "phase10-eval:live:hinglish", {})
    mixed = ContentCandidate(
        candidate_id="mixed-candidate",
        display_text=(
            "Tumhari chai ki speed dekh kar lagta hai hum dono different time zones mein hain."
        ),
        language="Hinglish",
        script="latin",
        primary_category="humor",
        secondary_categories=(),
        emotional_tone="playful",
        format="one-line",
        creative_intent="A mixed-language humor observation.",
        audience_hint="People who recognize the situation.",
        reading_time_seconds=4,
        knowledge_context=(),
        provider="gemini",
        model="gemini-3.5-flash-lite",
        prompt_version="phase23-test",
        generated_at="2026-12-22T00:00:00Z",
        validation_status="rejected",
        warnings=("hinglish_requires_hindi_and_english_mixture",),
        run_id="old-run",
    )
    store.save_candidate(
        mixed,
        status="rejected",
        rejections=("hinglish_requires_hindi_and_english_mixture",),
    )
    result = store.revalidate_hinglish_language()
    assert result["checked"] == 1
    assert result["restored_usable"] == 1
    assert result["reclassified_rejected"] == 0
    restored = store.candidates()[0]
    assert restored["record_status"] == "usable"
    assert restored["validation_history"][-1]["check"] == "hinglish_language"


def test_stored_candidate_matching_approved_example_is_rejected(tmp_path: Path) -> None:
    import shutil

    project_root = Path(__file__).resolve().parents[1]
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    shutil.copy(project_root / "config" / "creative-calibration.json", config_dir)
    example = load_examples(tmp_path)[0]
    store = ContentStore(tmp_path)
    store.start("old-run", "2026-12-22T00:00:00Z", "old-calibration-sample", {})
    item = ContentCandidate(
        candidate_id="copy-candidate",
        display_text=example["text"],
        language=example["language"],
        script="latin",
        primary_category="love",
        secondary_categories=(),
        emotional_tone="warm",
        format="one-line",
        creative_intent="A test candidate.",
        audience_hint="A test audience.",
        reading_time_seconds=3,
        knowledge_context=(),
        provider="gemini",
        model="gemini-3.5-flash-lite",
        prompt_version="phase10-content-v4",
        generated_at="2026-12-22T00:00:00Z",
        validation_status="usable",
        run_id="old-run",
    )
    store.save_candidate(item, status="usable")
    result = store.revalidate_calibration_similarity()
    assert result["reclassified_rejected"] == 1
    assert store.candidates()[0]["record_status"] == "rejected"


def test_production_script_rejects_urdu_and_classifies_language_separately() -> None:
    from reelstudio.creativity.integrity import classify_latin_language

    assert classify_latin_language("Kuch log zindagi mein sukoon bankar aate hain.") == "Hindi"
    assert (
        classify_latin_language("Kuch friendships mein daily baat karna zaroori nahi hota.")
        == "Hinglish"
    )
    assert classify_latin_language("Some people make life feel simple and easy.") == "English"
    urdu = "".join(map(chr, (0x0645, 0x062C, 0x06BE, 0x06D2, 0x0020, 0x062A, 0x0645)))
    assert not check_candidate(
        urdu,
        "Hindi",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
    ).accepted


def test_phase23_language_classifier_on_manually_labeled_examples() -> None:
    from reelstudio.creativity.integrity import classify_latin_language

    examples = [
        ("Aarav and Maya planned the train trip.", "English"),
        ("Some people make an ordinary afternoon feel lighter.", "English"),
        ("The city looked different after rain.", "English"),
        ("I still laugh at that voice note from midnight.", "English"),
        ("A friend sent a message before the movie started.", "English"),
        ("The second bus arrived just before the office closed.", "English"),
        ("We made a plan to leave early, but stayed anyway.", "English"),
        ("Your favorite song can change the whole evening.", "English"),
        ("Every Sunday, the kitchen feels quieter.", "English"),
        ("Aarav found a better route home.", "English"),
        ("Kabhi kabhi ghar ki yaad aati hai.", "Hindi"),
        ("Mujhe tumhari awaaz bahut yaad aati hai.", "Hindi"),
        ("Apne log door ho kar bhi apne hi lagte hain.", "Hindi"),
        ("Kal raat bahut der tak baat hui.", "Hindi"),
        ("Jab baarish hoti hai, purani gali yaad aati hai.", "Hindi"),
        ("Bas thoda sa waqt apne liye rakhna hai.", "Hindi"),
        ("Usne kaha sab theek hai, par aankhon ne nahi maana.", "Hindi"),
        ("Muje tumse baat karni hai.", "Hindi"),
        ("Hum dono ghar jaldi laut aaye.", "Hindi"),
        ("Mera dil ab halka sa lag raha hai.", "Hindi"),
        (
            "Tumhari chai banane ki speed dekh kar lagta hai ki hum dono ke alag alag time "
            "zone mein relationship chal rahe hain.",
            "Hinglish",
        ),
        (
            "Online sale par free delivery dekh kar aise khareedari karte hain jaise shipping "
            "charge bachane par Nobel prize milne wala ho.",
            "Hinglish",
        ),
        (
            "Jab bhi khud ko productive samajhne ki galatfahmi hoti hai, mai apne screen time "
            "ka weekly report khol kar turant humility sikh leta hoon.",
            "Hinglish",
        ),
        ("The cab late hai, but at least hum saath hain.", "Hinglish"),
        ("Yeh playlist meri commute ko thoda less boring bana deti hai.", "Hinglish"),
        ("Kal ka exam scary lag raha hai, but we have a plan.", "Hinglish"),
        ("Mujhe coffee pasand hai, but tumhari wali chai still wins.", "Hinglish"),
        ("Meeting khatam hui toh we went straight for momos.", "Hinglish"),
        ("Yeh old photo dekh kar mood instantly better ho gaya.", "Hinglish"),
        ("Friends ke saath woh short trip abhi tak best memory hai.", "Hinglish"),
        ("Aaj ka scene simple hai, bas thoda slow ho jao.", "Hinglish"),
        ("Tumhari story dekhi and ab reply ka wait kar rahi hoon.", "Hinglish"),
        ("Theek hai.", None),
        ("Yaar.", None),
        ("Bas.", None),
        ("Nice.", None),
        ("तुम्हें बहुत याद किया।", None),
        ("مجھے تمہاری یاد آتی ہے۔", None),
        ("Tumhe याद aati hai.", None),
        ("12345 !!!", None),
    ]
    assert len(examples) == 40
    outcomes = [classify_latin_language(text) for text, _ in examples]
    assert outcomes == [expected for _, expected in examples]
    for text, expected in examples:
        if expected is not None:
            check = check_candidate(
                text,
                expected,
                minimum_words=None,
                maximum_words=None,
                reference_hashes=set(),
            )
            assert check.accepted, (text, expected, check)
        else:
            assert not check_candidate(
                text,
                "Hinglish",
                minimum_words=None,
                maximum_words=None,
                reference_hashes=set(),
            ).accepted


def test_hinglish_language_uncertainty_is_distinct_from_monolingual_failures() -> None:
    uncertain = check_candidate(
        "Theek hai.",
        "Hinglish",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
    )
    assert not uncertain.accepted
    assert uncertain.rejection_reasons == ("hinglish_language_uncertain",)
    assert uncertain.warnings


@pytest.mark.parametrize(
    "text",
    [
        (
            "Sabse mushkil phase heartbreak ka woh nahi jab rona aaye, "
            "woh hai jab tumhein farq padna band ho."
        ),
        "POV: Jab tum khud ko convince kar rahe ho, par phone silent mode par nahi hai.",
    ],
)
def test_natural_english_loan_words_are_recognized_in_hinglish(text: str) -> None:
    check = check_candidate(
        text,
        "Hinglish",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
    )
    assert check.accepted, check.rejection_reasons


def test_known_social_media_cliches_are_flagged_without_broadly_rejecting_original_lines() -> None:
    room = check_candidate(
        "I used to think peace was an empty room, but then you walked into mine.",
        "English",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
    )
    road = check_candidate(
        "Kuch log raste me milte hain, manzil banne ke liye nahi.",
        "Hindi",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
    )
    fresh = check_candidate(
        "Growth can be letting one disagreement end before the last word.",
        "English",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
    )
    assert "familiar_social_media_cliche" in room.rejection_reasons
    assert "familiar_social_media_cliche" in road.rejection_reasons
    assert "familiar_social_media_cliche" not in fresh.rejection_reasons


def test_exact_reference_text_is_checked_as_hash_only() -> None:
    import hashlib

    text = "An exact local sentence."
    digest = hashlib.sha256(text.casefold().encode()).hexdigest()
    check = check_candidate(
        text, "English", minimum_words=None, maximum_words=None, reference_hashes={digest}
    )
    assert "exact_local_reference_text_match" in check.rejection_reasons


def test_batch_similarity_is_lightweight_and_bounded() -> None:
    assert batch_similarity("we walked home after school", "we walked home after school") == 1
    assert 0 < batch_similarity("we walked home after school", "we walked home in rain") < 1
    assert batch_similarity("tea at home", "a completely different night") == 0


def test_context_formatter_only_formats_allowlisted_aggregate_items() -> None:
    context = format_sanitized_context(
        ({"dimension": "emotion", "trait": "reflective", "support_count": 4},)
    )
    assert "reflective" in context
    assert "support 4" in context
    assert "profile_id" not in context
    assert format_sanitized_context(()) is None


def test_v4_prompt_uses_concept_first_and_optional_research_context() -> None:
    prompt = build_prompt(
        count=3,
        language="Hindi",
        category=None,
        emotional_tone=None,
        format=None,
        minimum_words=None,
        maximum_words=None,
        guidance=None,
        slots=(
            {"category": "love", "format": "natural shayari"},
            {"category": "heartbreak", "format": "direct one-line"},
            {"category": "humor", "format": "short dialogue"},
        ),
        calibration_examples=(
            {"id": "love-en", "language": "English", "text": "Calibration example only."},
        ),
        research_formats=("POV",),
        research_topics=("friendship",),
        research_trend_notes=("manual note",),
    )
    assert PROMPT_VERSION == "phase25-creative-intel-v7"
    assert "Everyday objects and domestic scenes are optional" in SYSTEM_INSTRUCTION
    assert "Metaphor and rhyme are optional" in SYSTEM_INSTRUCTION
    assert "natural shayari" in prompt
    assert "heartbreak" in prompt
    assert "humor" in prompt
    assert "current trends" in SYSTEM_INSTRUCTION
    assert "stock quote" in SYSTEM_INSTRUCTION
    assert "Do not make all candidates direct or image-free" in SYSTEM_INSTRUCTION
    assert "concept first" in prompt.casefold()
    assert "Calibration example only" in prompt
    assert "never reuse" in prompt.casefold()
    assert "Writing formats: POV" in prompt
    assert "not to be described as currently trending" in prompt


def test_relevant_knowledge_retrieval_includes_writing_structure_only(monkeypatch) -> None:
    import reelstudio.creativity.knowledge as knowledge

    monkeypatch.setattr(
        knowledge,
        "_writing_evidence",
        lambda _root: [
            {
                "reference_id": f"id-{index}",
                "language": "english",
                "themes": {"romantic"},
                "structures": {"one-line", "short"},
            }
            for index in range(4)
        ],
    )
    context = knowledge.retrieve_sanitized_context(
        Path("."), category="love", emotional_tone=None, language="English", format="two line"
    )
    assert {item["trait"] for item in context} == {"one-line", "short"}
    assert all(item["support_count"] == 4 for item in context)
    formatted = format_sanitized_context(context)
    assert "private source" not in formatted
    assert "private-profile" not in formatted


def test_calibration_selector_is_language_and_theme_relevant(tmp_path: Path) -> None:
    examples = load_examples(Path(__file__).resolve().parents[1])
    selected = select_examples(
        examples, language="Hindi", category="nostalgia", format="one-line", limit=2
    )
    assert selected
    assert all(item["language"] == "Hindi" for item in selected)
    assert any("nostalgia" in item["id"] for item in selected)
    source = next(item for item in examples if item["id"] == "nostalgia-hi")
    chosen = next(item for item in selected if item["id"] == "nostalgia-hi")
    assert any(0x0900 <= ord(character) <= 0x097F for character in source["text"])
    assert chosen["text"] == "Pehle chhuttiyon ka intezaar hota tha, ab purane dino ka."
    assert not any("\\u0900" <= character <= "\\u097f" for character in chosen["text"])


def test_research_context_validation_is_bounded() -> None:
    request = ContentRequest(
        count=1,
        research_formats=("POV",),
        research_topics=("friendship",),
        research_trend_notes=("unverified notes",),
    )
    assert request.research_topics == ("friendship",)
    with pytest.raises(ContentValidationError):
        ContentRequest(count=1, research_formats=("x" * 97,))


def test_knowledge_context_strips_profile_identity_evidence_and_source_text(monkeypatch) -> None:
    import reelstudio.creativity.knowledge as knowledge

    monkeypatch.setattr(
        knowledge,
        "_writing_evidence",
        lambda _root: [
            {
                "reference_id": f"id-{index}",
                "language": "english",
                "themes": {"friendship"},
                "structures": {"one-line", "short"},
            }
            for index in range(4)
        ],
    )
    context = knowledge.retrieve_sanitized_context(
        Path("."), category="friendship", emotional_tone=None, language="English"
    )
    assert any(item["trait"] == "one-line" for item in context)
    formatted = format_sanitized_context(context)
    assert "private-profile" not in formatted
    assert "id-0" not in formatted


def test_mixed_language_live_response_preserves_independent_language_metadata(
    tmp_path: Path,
) -> None:
    client = FakeClient(
        {
            "candidates": [
                candidate("A quiet thought for the train ride.", "English"),
                candidate("Kuch log zindagi mein sukoon bankar aate hain.", "Hindi"),
                candidate("Kuch friendships mein daily baat karna zaroori nahi hota.", "Hinglish"),
            ]
        }
    )
    result = ContentGenerationEngine(tmp_path, client).generate(ContentRequest(count=3))
    assert [item["language"] for item in result["candidates"]] == [
        "English",
        "Hindi",
        "Hinglish",
    ]
    assert result["usable"] == 3


def test_supported_scripts_match_existing_bundled_font_coverage() -> None:
    root = Path(__file__).resolve().parents[1]
    catalog = FontCatalog(root)
    assert catalog.coverage("Inter", "A quiet line.")["supported"]
    assert catalog.coverage("Noto Sans Devanagari", "घर की छोटी बात।")["supported"]
    assert catalog.coverage("Noto Sans Devanagari", "chai और चाय")["supported"]


def test_ledger_uses_reported_success_usage_and_reconciles_only_network_denial(
    tmp_path: Path,
) -> None:
    path = tmp_path / "data" / "intelligence.sqlite3"
    ledger = UsageLedger(path)
    with ledger.connect() as db:
        db.execute(
            """INSERT INTO intelligence_requests
            (created_at,provider,model,task,status,attempt_count,estimated_input_tokens,
             estimated_output_token_reservation,reported_input_tokens,reported_output_tokens)
            VALUES(datetime('now'),?,?,?,?,?,?,?,?,?)""",
            ("gemini", "test", "ledger_test", "success", 1, 100, 300, 45, 60),
        )
        db.execute(
            """INSERT INTO intelligence_requests
            (created_at,provider,model,task,status,attempt_count,estimated_input_tokens,
             estimated_output_token_reservation,error_code)
            VALUES(datetime('now'),?,?,?,?,?,?,?,?)""",
            ("gemini", "test", "ledger_test", "failed", 1, 80, 120, "network_permission_denied"),
        )
        db.execute(
            """INSERT INTO intelligence_requests
            (created_at,provider,model,task,status,attempt_count,estimated_input_tokens,
             estimated_output_token_reservation,error_code)
            VALUES(datetime('now'),?,?,?,?,?,?,?,?)""",
            ("gemini", "test", "ledger_test", "failed", 2, 120, 200, "request_timeout"),
        )
    ledger = UsageLedger(path)
    summary = ledger.summary(provider="gemini")
    assert summary["reservations"] == 2
    assert summary["successful"] == 1
    assert summary["failed"] == 1
    assert summary["estimated_input_tokens"] == 165
    assert summary["reserved_output_tokens"] == 260
    assert summary["reconciled_pre_inference"] == 1


def test_existing_evaluation_run_id_is_reused_after_token_budget_failure(tmp_path: Path) -> None:
    store = ContentStore(tmp_path)
    run_id = "saved-run-id"
    task_key = "phase10-eval:live:english"
    store.start(run_id, "2026-12-21T09:30:00+00:00", task_key, {"count": 18})
    store.finish(run_id, status="failed", error_code="local_token_budget")
    store = ContentStore(tmp_path)
    batch_key = "phase10-eval:live:english:batch-1"
    assert store.resumable_run_id(batch_key) == run_id
    store.start(run_id, "2026-12-21T10:00:00+00:00", batch_key, {"count": 18, "prompt": "saved"})
    with store.connect() as db:
        row = db.execute(
            "SELECT task_key,status,metadata_json FROM content_runs WHERE run_id=?", (run_id,)
        ).fetchone()
    assert row["task_key"] == batch_key
    assert row["status"] == "running"
    assert '"prompt": "saved"' in row["metadata_json"]


def test_google_quota_day_uses_pacific_midnight_and_daylight_saving() -> None:
    assert _pacific_quota_day(datetime(2026, 12, 21, 7, 59, tzinfo=UTC)) == "2026-12-20"
    assert _pacific_quota_day(datetime(2026, 12, 21, 8, 0, tzinfo=UTC)) == "2026-12-21"
    assert _pacific_quota_day(datetime(2026, 3, 8, 9, 59, tzinfo=UTC)) == "2026-03-08"
    assert _pacific_quota_day(datetime(2026, 3, 8, 10, 0, tzinfo=UTC)) == "2026-03-08"
    assert _pacific_quota_day(datetime(2026, 11, 1, 8, 59, tzinfo=UTC)) == "2026-11-01"
    assert _pacific_quota_day(datetime(2026, 11, 1, 9, 0, tzinfo=UTC)) == "2026-11-01"


def test_generation_persists_structured_candidates_and_usage(tmp_path: Path, monkeypatch) -> None:
    import reelstudio.creativity.engine as engine_module

    monkeypatch.setattr(
        engine_module,
        "retrieve_sanitized_context",
        lambda *args, **kwargs: (
            {"dimension": "content", "trait": "conversational", "support_count": 3},
        ),
    )
    client = FakeClient()
    result = ContentGenerationEngine(tmp_path, client).generate(
        ContentRequest(language="English", category="friendship", count=1)
    )
    assert result["usable"] == 1
    item = result["candidates"][0]
    assert item["display_text"] == "The bus was late, so we shared the last orange."
    assert item["provider"] == "gemini"
    assert result["reported_input_tokens"] == 100
    request, authorization = client.requests[0]
    assert "conversational" in request.context
    assert authorization["allow_private_context"] is True
    assert "profile_id" not in request.context
    assert "evidence" not in request.context.casefold()
    assert request.max_output_tokens == 640
    assert (
        ContentGenerationEngine(tmp_path, client).store.candidates()[0]["record_status"] == "usable"
    )


def test_duplicate_and_malformed_provider_responses_are_visible(tmp_path: Path) -> None:
    repeated = candidate("We waited for the bus and shared an orange.")
    client = FakeClient({"candidates": [repeated, dict(repeated)]})
    result = ContentGenerationEngine(tmp_path, client).generate(ContentRequest(count=2))
    assert result["rejected"] == 2
    assert all(
        "near_duplicate_within_batch" in item["rejection_reasons"] for item in result["candidates"]
    )
    broken = FakeClient({"candidates": [{"display_text": "missing required metadata"}]})
    with pytest.raises(ContentGenerationError):
        ContentGenerationEngine(tmp_path / "broken", broken).generate(ContentRequest(count=1))


def test_provider_failure_persists_failed_run(tmp_path: Path) -> None:
    client = FakeClient(error=RuntimeError("simulated provider failure"))
    with pytest.raises(ContentGenerationError, match="saved run"):
        ContentGenerationEngine(tmp_path, client).generate(ContentRequest(count=1))
    with ContentGenerationEngine(tmp_path, client).store.connect() as db:
        assert db.execute("SELECT status FROM content_runs").fetchone()[0] == "failed"


def test_offline_mixed_language_mode_is_explicit_and_persistent(tmp_path: Path) -> None:
    result = ContentGenerationEngine(tmp_path, FakeClient()).generate(
        ContentRequest(count=3), offline=True
    )
    assert result["provider"] == "mock"
    assert [item["language"] for item in result["candidates"]] == ["English", "Hindi", "Hinglish"]
    assert all(
        "Explicit offline fixture" in item["creative_intent"] for item in result["candidates"]
    )


def test_failed_live_evaluation_can_resume_without_counting_offline_rows(tmp_path: Path) -> None:
    engine = ContentGenerationEngine(tmp_path, FakeClient())
    result = engine.evaluate(offline=True, resume=False)
    assert len(result["results"]) == 9
    assert result["candidate_total"] == 54
    assert result["complete"] is True
    assert len(engine.store.candidates()) == 54
    assert (
        engine.store.evaluation_progress()["phase10-eval:offline:v3:english:batch-1"] == "complete"
    )
    assert "phase10-eval:live:english" not in engine.store.evaluation_progress()
    assert len(engine.store.candidates_for_task("phase10-eval:offline:v3:english:batch-1")) == 6
    assert len(engine.store.evaluation_candidates(offline=True, prompt_version="v3")) == 54
    assert engine.store.evaluation_candidates(offline=False) == []


def test_creative_pilot_is_separate_and_resumes_three_language_batches(tmp_path: Path) -> None:
    engine = ContentGenerationEngine(tmp_path, FakeClient())
    result = engine.evaluate_creative_pilot(offline=True, resume=False)
    assert result["target"] == 6
    assert result["candidate_total"] == 6
    assert result["complete"] is True
    assert len(engine.store.candidates()) == 6
    assert engine.store.evaluation_candidates(offline=True, prompt_version="v3") == []
    second = engine.evaluate_creative_pilot(offline=True, resume=True)
    assert all(item["status"] == "resumed" for item in second["results"])
    assert len(engine.store.candidates()) == 6


def test_gallery_labels_prompt_versions_when_calibration_has_not_run(tmp_path: Path) -> None:
    path = write_gallery(tmp_path)
    assert "Latest prompt v4 calibration: 0 candidates" in path.read_text(encoding="utf-8")
