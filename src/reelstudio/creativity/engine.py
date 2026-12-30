"""Original multilingual candidate generation over Phase 9 intelligence services."""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

from reelstudio.creativity.calibration import load_examples, select_examples
from reelstudio.creativity.integrity import (
    batch_similarity,
    check_candidate,
    detect_script,
    load_reference_text_hashes,
)
from reelstudio.creativity.knowledge import format_sanitized_context, retrieve_sanitized_context
from reelstudio.creativity.models import ContentCandidate, ContentRequest, now_utc
from reelstudio.creativity.profile import load_creative_profile
from reelstudio.creativity.prompts import (
    PROMPT_VERSION,
    RESPONSE_SCHEMA,
    SYSTEM_INSTRUCTION,
    V8_PROMPT_VERSION,
    V8_SYSTEM_INSTRUCTION,
    V9_PROMPT_VERSION,
    V9_SYSTEM_INSTRUCTION,
    V10_PROMPT_VERSION,
    V10_SYSTEM_INSTRUCTION,
    build_prompt,
    build_v8_prompt,
    build_v9_prompt,
    build_v10_prompt,
)
from reelstudio.creativity.store import ContentStore
from reelstudio.intelligence.contracts import Capability, IntelligenceRequest
from reelstudio.typography.fonts import FontCatalog, FontLibraryError


class ContentGenerationError(RuntimeError):
    """Generation or response processing failed; persisted runs remain inspectable."""


class ContentGenerationEngine:
    def __init__(self, project_root: Path, client: Any) -> None:
        self.root = project_root
        self.client = client
        self.store = ContentStore(project_root)
        self.reference_hashes = load_reference_text_hashes(project_root)
        try:
            self.font_catalog = FontCatalog(project_root)
        except (OSError, FontLibraryError):
            self.font_catalog = None

    def generate(self, request: ContentRequest, *, offline: bool = False) -> dict[str, Any]:
        return self._generate(request, offline=offline)

    def _generate(
        self,
        request: ContentRequest,
        *,
        offline: bool,
        slots: tuple[dict[str, str], ...] = (),
        task_key: str | None = None,
        resume_run: bool = True,
    ) -> dict[str, Any]:
        task_name = task_key or f"generation:{uuid.uuid4()}"
        resumable_id = self.store.resumable_run_id(task_name) if task_key and resume_run else None
        run_id = resumable_id or str(uuid.uuid4())
        created_at = now_utc()
        profile_cfg = load_creative_profile(self.root)
        if profile_cfg.active_profile == "v10":
            active_prompt_version = V10_PROMPT_VERSION
            active_sys_instruction = V10_SYSTEM_INSTRUCTION
            active_builder = build_v10_prompt
        elif profile_cfg.active_profile == "v9":
            active_prompt_version = V9_PROMPT_VERSION
            active_sys_instruction = V9_SYSTEM_INSTRUCTION
            active_builder = build_v9_prompt
        elif profile_cfg.active_profile == "v8":
            active_prompt_version = V8_PROMPT_VERSION
            active_sys_instruction = V8_SYSTEM_INSTRUCTION
            active_builder = build_v8_prompt
        else:
            active_prompt_version = PROMPT_VERSION
            active_sys_instruction = SYSTEM_INSTRUCTION
            active_builder = build_prompt
        request_data = {
            "language": request.language,
            "output_script": request.output_script,
            "category": request.category,
            "emotional_tone": request.emotional_tone,
            "format": request.format,
            "count": request.count,
            "prompt_version": active_prompt_version,
            "creative_profile": profile_cfg.active_profile,
            "offline": offline,
        }
        context_items = ()
        selected_examples: tuple[dict[str, str], ...] = ()
        all_calibration_examples = load_examples(self.root)
        if not offline:
            filters = [(request.category, request.emotional_tone)]
            filters.extend(
                (slot["category"], slot.get("emotional_tone", request.emotional_tone))
                for slot in slots
            )
            combined: dict[tuple[object, object, object], dict[str, object]] = {}
            for category, tone in filters:
                for item in retrieve_sanitized_context(
                    self.root,
                    category=category,
                    emotional_tone=tone,
                    language=request.language,
                    format=request.format,
                ):
                    key = (item.get("dimension"), item.get("trait"), item.get("support_count"))
                    combined[key] = item
            context_items = tuple(combined[key] for key in sorted(combined, key=str)[:12])
            selected: dict[str, dict[str, str]] = {}
            targets = slots or (
                {
                    "category": request.category or "",
                    "format": request.format or "",
                    "emotional_tone": request.emotional_tone or "",
                },
            )
            for target in targets:
                for example in select_examples(
                    all_calibration_examples,
                    language=request.language,
                    category=target.get("category"),
                    format=target.get("format"),
                    limit=1,
                ):
                    selected[example["id"]] = example
            selected_examples = tuple(list(selected.values())[:4])
        context = format_sanitized_context(context_items)
        recent_concepts: tuple[str, ...] = ()
        if not offline:
            try:
                seen_c: list[str] = []
                for row in self.store.candidates()[-28:]:
                    intent = " ".join(str(row.get("creative_intent") or "").split())
                    if intent and len(intent) <= 100 and intent not in seen_c:
                        seen_c.append(intent)
                    if len(seen_c) >= 12:
                        break
                recent_concepts = tuple(seen_c)
            except Exception:
                recent_concepts = ()
        prompt = active_builder(
            count=request.count,
            language=request.language,
            output_script=request.output_script,
            category=request.category,
            emotional_tone=request.emotional_tone,
            format=request.format,
            minimum_words=request.minimum_words,
            maximum_words=request.maximum_words,
            guidance=request.creative_guidance,
            trend_context=request.trend_context,
            slots=slots,
            calibration_examples=selected_examples,
            research_formats=request.research_formats,
            research_topics=request.research_topics,
            research_trend_notes=request.research_trend_notes,
            recent_concepts=recent_concepts,
        )
        request_data["prompt"] = prompt
        request_data["sanitized_knowledge_context"] = context
        self.store.start(run_id, created_at, task_name, request_data)
        try:
            if offline:
                payload = _offline_payload(request, slots)
                provider, model, elapsed, input_tokens, output_tokens = (
                    "mock",
                    "deterministic-content-v1",
                    0.0,
                    None,
                    None,
                )
            else:
                response = self.client.generate(
                    IntelligenceRequest(
                        task="original_content_generation",
                        prompt=prompt,
                        capabilities=frozenset({Capability.TEXT, Capability.STRUCTURED}),
                        language=request.language,
                        response_schema=RESPONSE_SCHEMA,
                        system_instruction=active_sys_instruction,
                        template_id="creative_eval",
                        temperature=0.82,
                        # Successful 3-candidate responses used 405-453 output tokens.
                        # Reserve 590 tokens for 3 (30% above the observed maximum) and
                        # scale by 130 per candidate with a 512-token floor.
                        max_output_tokens=min(3600, max(640, 260 + request.count * 180)),
                        context=context,
                    ),
                    allow_private_context=bool(context),
                )
                payload = response.data
                provider, model, elapsed = (
                    response.provider,
                    response.model,
                    response.elapsed_seconds,
                )
                input_tokens, output_tokens = (
                    response.reported_input_tokens,
                    response.reported_output_tokens,
                )
            if not isinstance(payload, dict) or not isinstance(payload.get("candidates"), list):
                raise ContentGenerationError(
                    "Structured response did not contain a candidates array"
                )
            candidates = self._normalize(
                payload["candidates"], request, context_items, run_id, provider, model
            )
            # Build normalized exact-text history set (punctuation/case/whitespace stripped)
            # so repeats like '...became...' vs '...became.' can never pass live generation.
            from reelstudio.originality.models import normalize_text as _norm_text

            historical_norm_texts = {
                _norm_text(str(row.get("display_text") or ""))
                for row in self.store.candidates()
                if row.get("display_text") and row.get("run_id") != run_id
            }
            historical_norm_texts.discard("")
            usable = rejected = 0
            for candidate in candidates:
                check = check_candidate(
                    candidate.display_text,
                    candidate.language,
                    minimum_words=request.minimum_words,
                    maximum_words=request.maximum_words,
                    reference_hashes=self.reference_hashes,
                    requested_language=request.language,
                )
                similarity = max(
                    (
                        batch_similarity(candidate.display_text, other.display_text)
                        for other in candidates
                        if other.candidate_id != candidate.candidate_id
                    ),
                    default=0,
                )
                reasons = list(check.rejection_reasons)
                warnings = list(check.warnings)
                cand_norm = _norm_text(candidate.display_text)
                if cand_norm and cand_norm in historical_norm_texts:
                    reasons.append("exact_normalized_history_duplicate")
                if self.font_catalog is None:
                    warnings.append("local_glyph_check_unavailable")
                else:
                    coverage = self.font_catalog.coverage("Inter", candidate.display_text)
                    if not coverage.get("supported", False):
                        reasons.append("missing_bundled_font_glyphs")
                if similarity >= 0.78:
                    reasons.append("near_duplicate_within_batch")
                elif similarity >= 0.58:
                    warnings.append("possibly_similar_within_batch")
                example_similarity = max(
                    (
                        batch_similarity(
                            candidate.display_text,
                            str(
                                example.get("roman_text", example["text"])
                                if candidate.language == "Hindi"
                                else example["text"]
                            ),
                        )
                        for example in all_calibration_examples
                    ),
                    default=0,
                )
                if example_similarity >= 0.78:
                    reasons.append("too_close_to_calibration_example")
                elif example_similarity >= 0.58:
                    warnings.append("review_for_similarity_to_calibration_example")
                candidate = _with_validation(candidate, reasons, warnings)
                self.store.save_candidate(
                    candidate, status=candidate.validation_status, rejections=tuple(reasons)
                )
                if candidate.validation_status == "usable":
                    usable += 1
                else:
                    rejected += 1
            if len(candidates) != request.count:
                self.store.finish(
                    run_id,
                    status="partial",
                    provider=provider,
                    model=model,
                    latency_seconds=elapsed,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    error_code="candidate_count_mismatch",
                )
                raise ContentGenerationError(
                    f"Requested {request.count} candidates; provider returned {len(candidates)}"
                )
            self.store.finish(
                run_id,
                status="complete",
                provider=provider,
                model=model,
                latency_seconds=elapsed,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
            return {
                "run_id": run_id,
                "status": "complete",
                "provider": provider,
                "model": model,
                "latency_seconds": elapsed,
                "reported_input_tokens": input_tokens,
                "reported_output_tokens": output_tokens,
                "requested": request.count,
                "usable": usable,
                "rejected": rejected,
                "candidates": self.store.candidates(run_id=run_id),
            }
        except Exception as exc:
            code = getattr(exc, "code", "content_generation_error")
            provider_config = getattr(self.client, "providers", {}).get("gemini")
            spec = getattr(provider_config, "spec", None)
            self.store.finish(
                run_id,
                status="failed",
                provider=getattr(spec, "provider", None),
                model=getattr(spec, "model", None),
                error_code=str(code),
            )
            if isinstance(exc, ContentGenerationError):
                raise
            raise ContentGenerationError(
                f"Generation stopped ({code}); saved run {run_id} can be inspected or resumed."
            ) from exc

    def _normalize(
        self,
        raw: list[Any],
        request: ContentRequest,
        context_items: tuple[dict[str, object], ...],
        run_id: str,
        provider: str,
        model: str,
    ) -> list[ContentCandidate]:
        result: list[ContentCandidate] = []
        for item in raw:
            if not isinstance(item, dict):
                raise ContentGenerationError("A candidate entry was not an object")
            required = {
                "display_text",
                "language",
                "primary_category",
                "secondary_categories",
                "emotional_tone",
                "format",
                "creative_intent",
                "audience_hint",
            }
            if not required.issubset(item):
                raise ContentGenerationError("A candidate is missing required structured metadata")
            if not isinstance(item.get("secondary_categories"), list):
                raise ContentGenerationError("secondary_categories must be an array")
            if not all(isinstance(value, str) for value in item["secondary_categories"]):
                raise ContentGenerationError("secondary_categories entries must be strings")
            if any(
                not isinstance(item.get(field), str)
                for field in (
                    "display_text",
                    "primary_category",
                    "emotional_tone",
                    "format",
                    "creative_intent",
                    "audience_hint",
                )
            ):
                raise ContentGenerationError("Candidate text and metadata fields must be strings")
            language = item.get("language", request.language or "English")
            if language not in {"English", "Hindi", "Hinglish"}:
                raise ContentGenerationError("A candidate used an unsupported language")
            display = item.get("display_text")
            if not isinstance(display, str):
                raise ContentGenerationError("A candidate is missing display_text")
            words = len(re.findall(r"[\w\u0900-\u097f]+", display, re.UNICODE))
            reading_time = max(2, min(30, round(words / (3.2 if language == "Hindi" else 3.5)) + 1))
            result.append(
                ContentCandidate(
                    candidate_id=str(uuid.uuid4()),
                    display_text=display,
                    language=language,
                    script=detect_script(display),
                    primary_category=str(
                        item.get("primary_category") or request.category or "everyday"
                    ),
                    secondary_categories=tuple(
                        str(v) for v in item.get("secondary_categories", [])
                    ),
                    emotional_tone=str(
                        item.get("emotional_tone") or request.emotional_tone or "observational"
                    ),
                    format=str(item.get("format") or request.format or "short expression"),
                    creative_intent=str(item.get("creative_intent", "")),
                    audience_hint=str(item.get("audience_hint", "")),
                    reading_time_seconds=reading_time,
                    knowledge_context=context_items,
                    provider=provider,
                    model=model,
                    prompt_version=PROMPT_VERSION,
                    generated_at=now_utc(),
                    validation_status="pending",
                    run_id=run_id,
                    presentation="Roman Hindi" if language == "Hindi" else language,
                )
            )
        return result

    def evaluate(
        self, *, offline: bool = False, resume: bool = True, batch_size: int = 6
    ) -> dict[str, Any]:
        if not 1 <= batch_size <= 18:
            raise ValueError("Evaluation batch size must be from 1 through 18")
        categories = (
            "love",
            "sadness",
            "heartbreak",
            "motivation",
            "humor",
            "life lessons",
            "friendship",
            "nostalgia",
            "everyday relatability",
        )
        formats = (
            "one-line",
            "short multiline",
            "conversation",
            "POV",
            "poetic",
            "one-line",
            "question",
            "shayari",
            "relatable observation",
            "short multiline",
            "dialogue",
            "poetic",
            "one-line",
            "POV",
            "conversation",
            "question",
            "short multiline",
            "observational humor",
        )
        mode = "offline" if offline else "live"
        progress = self.store.evaluation_progress() if resume else {}
        results = []
        batch_count = (18 + batch_size - 1) // batch_size
        interrupted = False
        for language in ("English", "Hindi", "Hinglish"):
            for batch_index in range(batch_count):
                first = batch_index * batch_size
                slots = tuple(
                    {"category": categories[index // 2], "format": formats[index]}
                    for index in range(first, min(first + batch_size, 18))
                )
                batch_number = batch_index + 1
                task_key = f"phase10-eval:{mode}:v3:{language.lower()}:batch-{batch_number}"
                existing = self.store.candidates_for_task(task_key)
                if progress.get(task_key) == "complete":
                    results.append(
                        {
                            "language": language,
                            "batch": batch_number,
                            "status": "resumed",
                            "candidates": len(existing),
                            "usable": sum(
                                item.get("record_status") == "usable" for item in existing
                            ),
                        }
                    )
                    continue
                try:
                    result = self._generate(
                        ContentRequest(language=language, count=len(slots)),
                        offline=offline,
                        slots=slots,
                        task_key=task_key,
                        resume_run=resume,
                    )
                    results.append(
                        {
                            "language": language,
                            "batch": batch_number,
                            "status": "complete",
                            **result,
                        }
                    )
                    progress[task_key] = "complete"
                except ContentGenerationError as exc:
                    results.append(
                        {
                            "language": language,
                            "batch": batch_number,
                            "status": "interrupted",
                            "error": str(exc),
                        }
                    )
                    interrupted = True
                    break
            if interrupted:
                break
        actual = self.store.evaluation_candidates(offline=offline, prompt_version="v3")
        usable = [item for item in actual if item.get("record_status") == "usable"]
        return {
            "target": 54,
            "candidate_total": len(actual),
            "usable_total": len(usable),
            "results": results,
            "complete": len(actual) >= 54
            and all(
                progress.get(f"phase10-eval:{mode}:v3:{language.lower()}:batch-{batch_number}")
                == "complete"
                for language in ("English", "Hindi", "Hinglish")
                for batch_number in range(1, batch_count + 1)
            ),
        }

    def evaluate_creative_pilot(
        self, *, offline: bool = False, resume: bool = True
    ) -> dict[str, Any]:
        """Run a six-candidate targeted prompt refinement across three languages."""
        plan = {
            "English": (
                {
                    "category": "love",
                    "format": "concise romantic one-liner",
                    "emotional_tone": "warm and sincere",
                    "direction": (
                        "Avoid the familiar home/destination comparison; find a fresh angle."
                    ),
                },
                {
                    "category": "humor",
                    "format": "short dialogue",
                    "emotional_tone": "playful and recognizable",
                    "direction": (
                        "Use spoken banter and a clean payoff; avoid therapy/corporate jargon."
                    ),
                },
            ),
            "Hindi": (
                {
                    "category": "love",
                    "format": "natural Hindi shayari",
                    "emotional_tone": "tender and expressive",
                    "direction": (
                        "Use fresh conversational Hindi; avoid stock eyes, time-stopping, "
                        "and ornate lines."
                    ),
                },
                {
                    "category": "heartbreak",
                    "format": "concise emotional line",
                    "emotional_tone": "aching and honest",
                    "direction": (
                        "Name the changed bond directly; avoid empty-room or memory-photo imagery."
                    ),
                },
            ),
            "Hinglish": (
                {
                    "category": "heartbreak",
                    "format": "short POV expression",
                    "emotional_tone": "open and emotionally precise",
                    "direction": (
                        "Use a natural spoken mix; avoid invented dates or overly specific scenes."
                    ),
                },
                {
                    "category": "humor",
                    "format": "concise witty one-liner",
                    "emotional_tone": "light and relatable",
                    "direction": (
                        "Make it sound like a friend talking; avoid generic "
                        "adulting/snack punchlines."
                    ),
                },
            ),
        }
        mode = "offline" if offline else "live"
        progress = self.store.evaluation_progress() if resume else {}
        results = []
        for language, slots in plan.items():
            task_key = f"phase10-pilot:{mode}:v3:{language.lower()}"
            existing = self.store.candidates_for_task(task_key)
            if progress.get(task_key) == "complete":
                results.append(
                    {
                        "language": language,
                        "status": "resumed",
                        "candidates": len(existing),
                        "usable": sum(item.get("record_status") == "usable" for item in existing),
                    }
                )
                continue
            try:
                result = self._generate(
                    ContentRequest(language=language, count=2),
                    offline=offline,
                    slots=slots,
                    task_key=task_key,
                    resume_run=resume,
                )
                results.append({"language": language, "status": "complete", **result})
                progress[task_key] = "complete"
            except ContentGenerationError as exc:
                results.append({"language": language, "status": "interrupted", "error": str(exc)})
                break
        pilot_candidates = self.store.candidates_for_prefix(f"phase10-pilot:{mode}:v3:")
        return {
            "target": 6,
            "candidate_total": len(pilot_candidates),
            "usable_total": sum(item.get("record_status") == "usable" for item in pilot_candidates),
            "results": results,
            "complete": len(pilot_candidates) == 6
            and all(
                progress.get(f"phase10-pilot:{mode}:v3:{language.lower()}") == "complete"
                for language in plan
            ),
        }

    def evaluate_calibration(self, *, resume: bool = True) -> dict[str, Any]:
        """Run a separate 12-candidate v4 calibration across language and theme diversity."""
        plan: dict[str, tuple[dict[str, str], ...]] = {
            "English": (
                {
                    "category": "heartbreak",
                    "format": "direct one-line expression",
                    "emotional_tone": "honest",
                },
                {
                    "category": "friendship",
                    "format": "short nostalgic observation",
                    "emotional_tone": "warm",
                },
                {
                    "category": "humor",
                    "format": "relatable premise or short dialogue",
                    "emotional_tone": "playful",
                },
                {
                    "category": "life",
                    "format": "thoughtful concise observation",
                    "emotional_tone": "reflective",
                },
            ),
            "Hindi": (
                {
                    "category": "nostalgia",
                    "format": "natural Devanagari one-liner",
                    "emotional_tone": "tender",
                },
                {
                    "category": "motivation",
                    "format": "grounded concise expression",
                    "emotional_tone": "hopeful",
                },
                {
                    "category": "shayari",
                    "format": "natural two-line shayari",
                    "emotional_tone": "quietly affectionate",
                },
                {
                    "category": "heartbreak",
                    "format": "direct emotional realization",
                    "emotional_tone": "wistful",
                },
            ),
            "Hinglish": (
                {
                    "category": "friendship",
                    "format": "spoken one-line observation",
                    "emotional_tone": "affectionate",
                },
                {
                    "category": "humor",
                    "format": "recognizable short comic premise",
                    "emotional_tone": "playful",
                },
                {
                    "category": "romance",
                    "format": "direct concise line",
                    "emotional_tone": "sincere",
                },
                {
                    "category": "pov",
                    "format": "POV-style expression",
                    "emotional_tone": "relatable",
                },
            ),
        }
        progress = self.store.evaluation_progress() if resume else {}
        results: list[dict[str, Any]] = []
        interrupted = False
        for language, slots in plan.items():
            task_key = f"phase10-calibration:live:v4:{language.lower()}"
            existing = self.store.candidates_for_task(task_key)
            if progress.get(task_key) == "complete":
                results.append(
                    {
                        "language": language,
                        "status": "resumed",
                        "candidates": len(existing),
                        "usable": sum(item.get("record_status") == "usable" for item in existing),
                    }
                )
                continue
            try:
                result = self._generate(
                    ContentRequest(language=language, count=len(slots)),
                    offline=False,
                    slots=slots,
                    task_key=task_key,
                    resume_run=resume,
                )
                results.append({"language": language, "status": "complete", **result})
                progress[task_key] = "complete"
            except ContentGenerationError as exc:
                results.append({"language": language, "status": "interrupted", "error": str(exc)})
                interrupted = True
                break
        items = self.store.candidates_for_prefix("phase10-calibration:live:v4:")
        return {
            "target": 12,
            "candidate_total": len(items),
            "usable_total": sum(item.get("record_status") == "usable" for item in items),
            "results": results,
            "complete": not interrupted
            and all(
                progress.get(f"phase10-calibration:live:v4:{language.lower()}") == "complete"
                for language in plan
            ),
        }


def _with_validation(
    candidate: ContentCandidate, reasons: list[str], warnings: list[str]
) -> ContentCandidate:
    from dataclasses import replace

    return replace(
        candidate,
        validation_status="usable" if not reasons else "rejected",
        warnings=tuple([*warnings, *reasons]),
    )


def _offline_payload(request: ContentRequest, slots: tuple[dict[str, str], ...]) -> dict[str, Any]:
    sample = {
        "English": [
            "The kettle clicked off; nobody rushed to fill the silence.",
            "POV: you opened the chat, typed ‘you up?’ and remembered you deserve sleep.",
            "We split the last samosa and both pretended not to notice the smaller half.",
        ],
        "Hindi": [
            "Chai thandi ho gayi, par baat abhi khatam nahi hui thi.",
            "Kabhi kabhi shuruat bas itni hoti hai: aaj ek kaam poora kar liya.",
            "Ghar ki yaad tab aati hai, jab dal mein namak bilkul waisa hi ho.",
        ],
        "Hinglish": [
            "Usne ‘reached?’ poocha; bas itna sa text kaafi tha.",
            "Plan fail hua, par chai ka break toh schedule pe tha.",
            "Mummy ka ‘khana kha lena’ abhi bhi best reminder hai.",
        ],
    }
    output = []
    for index in range(request.count):
        language = request.language or ("English", "Hindi", "Hinglish")[index % 3]
        slot = slots[index] if slots else {}
        text = sample[language][index % len(sample[language])]
        output.append(
            {
                "display_text": text,
                "language": language,
                "primary_category": slot.get("category", request.category or "everyday"),
                "secondary_categories": [],
                "emotional_tone": request.emotional_tone or "light",
                "format": slot.get("format", request.format or "short expression"),
                "creative_intent": "Explicit offline fixture; not a live model response.",
                "audience_hint": "Synthetic local test",
            }
        )
    return {"candidates": output}
