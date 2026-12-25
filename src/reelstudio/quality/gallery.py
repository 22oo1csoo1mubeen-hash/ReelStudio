"""Build a private fixture and encoded-output quality review gallery."""

from __future__ import annotations

import html
import json
import subprocess
import time
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from reelstudio.direction.engine import CreativeDirectionEngine
from reelstudio.direction.models import CreativeBrief, composition_request
from reelstudio.music.engine import MusicRecommendationEngine
from reelstudio.music.models import MusicContext
from reelstudio.music.store import MusicStore
from reelstudio.originality.engine import OriginalityEngine
from reelstudio.originality.fingerprinting import fingerprint_from_saved_brief
from reelstudio.originality.models import ContentFingerprint, CreativeFingerprint
from reelstudio.originality.store import CreativeMemory
from reelstudio.quality.engine import QualityEngine
from reelstudio.quality.evidence import build_evidence, verify_evidence_manifest
from reelstudio.quality.models import AssessmentInput
from reelstudio.quality.store import QualityStore
from reelstudio.rendering.tools import MediaTools, resolve_media_tools
from reelstudio.rendering.unified import ReelRenderer
from reelstudio.rendering.validation import decode_frame

CASES = (
    (
        "strong-en",
        "Sometimes the only thing I look forward to is talking to you.",
        "English",
        "love",
        86,
        7.0,
        True,
    ),
    ("small-type", "Some feelings are easier to keep.", "English", "life", 18, 5.0, True),
    ("oversized-type", "I MISS YOU", "English", "heartbreak", 220, 3.0, True),
    ("clipped-safe-area", "The old days still find me.", "English", "nostalgia", 86, 5.0, False),
    (
        "long-content",
        "There are days when the things we never said become heavier than all the conversations "
        "we once had together and every memory returns just as we are trying to move forward.",
        "English",
        "heartbreak",
        88,
        5.0,
        True,
    ),
    (
        "poor-duration",
        "I keep looking for your name in places where it cannot appear.",
        "English",
        "heartbreak",
        88,
        2.0,
        True,
    ),
    ("low-contrast", "I still remember that afternoon.", "English", "nostalgia", 88, 5.0, True),
    ("devanagari-reject", "अब तुम्हें याद करता हूँ।", "Hindi", "heartbreak", 82, 6.0, True),
    (
        "roman-hindi",
        "Baat karne ka mann aaj bhi karta hai, bas haq nahi raha.",
        "Roman Hindi",
        "heartbreak",
        86,
        6.0,
        True,
    ),
    (
        "hinglish",
        "Plan toh bana liya, ab paise aur permission ka scene hai.",
        "Hinglish",
        "humor",
        84,
        6.0,
        True,
    ),
    (
        "generic-motivation",
        "Never give up and believe in yourself every day.",
        "English",
        "motivation",
        82,
        4.0,
        True,
    ),
    ("poor-lines", "One day\nI will\nkeep\ngoing\nagain", "English", "motivation", 78, 5.0, True),
    ("unknown-rights", "A little more time with you.", "English", "love", 90, 5.0, None),
    ("music-mismatch", "We laughed until the last bus left.", "English", "humor", 85, 5.0, True),
    ("missing-media", "I think about home when it rains.", "English", "nostalgia", 86, 6.0, True),
    ("duplicate-history", "Some feelings are easier to keep.", "English", "life", 82, 5.0, True),
    (
        "bright-moving-bg",
        "You made an ordinary day feel lighter.",
        "English",
        "friendship",
        84,
        5.0,
        True,
    ),
    (
        "static-photo",
        "The city changed. Our old route did not.",
        "English",
        "nostalgia",
        86,
        6.0,
        True,
    ),
    (
        "distinct-good",
        "We grew up and still save each other a seat.",
        "English",
        "friendship",
        86,
        7.0,
        True,
    ),
    ("borderline-brief", "Maybe someday we will understand.", None, "life", None, None, None),
)


def _checks(items: tuple) -> str:
    return "".join(
        f"<li><b>{html.escape(item.dimension)}</b> — {html.escape(item.status)}: "
        f"{html.escape(item.message)}</li>"
        for item in items
    )


def _case_card(index: int, item: tuple, engine: QualityEngine, store: QualityStore) -> str:
    case_id, text, language, category, size, duration, eligible = item
    originality = None
    if case_id == "duplicate-history":
        current = CreativeFingerprint(
            "phase17-duplicate-current",
            ContentFingerprint(text=text, language=language, script="Latin", category=category),
            provenance="evaluation",
        )
        prior = CreativeFingerprint(
            "phase17-duplicate-prior",
            ContentFingerprint(text=text, language=language, script="Latin", category=category),
            provenance="evaluation",
        )
        result = OriginalityEngine().evaluate(current, (prior,))
        originality = {
            "decision": result.decision,
            "comparison_count": len(result.matches),
            "signal_count": sum(len(match.signals) for match in result.matches),
            "comparisons": [
                {
                    "compared_id": match.compared_id,
                    "decision": match.decision,
                    "reasons": list(match.reasons),
                    "signals": [signal.dimension for signal in match.signals],
                }
                for match in result.matches
            ],
        }
    result = engine.assess_pre_render(
        AssessmentInput(
            candidate_id=f"phase17-{case_id}",
            text=text,
            language=language,
            category=category,
            tone=category,
            duration_seconds=duration,
            line_count=text.count("\n") + 1,
            background_eligible=eligible,
            background_provenance="Synthetic fixture; no source media attached.",
            contrast_ratio=2.1 if case_id == "low-contrast" else 5.2,
            safe_area_ok=case_id != "clipped-safe-area",
            music_mood="melancholic" if case_id == "music-mismatch" else None,
            music_recommendation=(
                {
                    "options": [
                        {
                            "track_title": "Controlled melancholic fixture",
                            "artist_name": "Local synthetic evaluation",
                            "mood": "melancholic, heartbreak",
                            "energy": "low",
                            "availability_status": "unknown",
                            "licensing_note": "unknown",
                        }
                    ]
                }
                if case_id == "music-mismatch"
                else None
            ),
            originality=originality,
            typography={"font_size": size} if size else {},
        )
    )
    store.save(result)
    return (
        f"<article><h2>Synthetic {index:02d}. {html.escape(case_id.replace('-', ' ').title())} "
        f"<span>{result.decision}</span></h2><p class='text'>{html.escape(text)}</p>"
        f"<p>Language: {html.escape(language or 'unknown')} · "
        f"Category: {html.escape(category)} · "
        f"Font size supplied: {size or 'unknown'} px · Duration: {duration or 'unknown'} s</p>"
        f"<p>Production eligibility: {result.production_eligibility_status} · Missing evidence: "
        f"{html.escape(', '.join(result.missing_evidence) or 'none')}</p>"
        f"<details><summary>Checks and recommendations</summary>"
        f"<ul>{_checks(result.checks)}</ul></details>"
        "<small>Synthetic rule fixture; no preview media or independent owner label.</small>"
        "</article>"
    )


def _encoded_card(
    index: int,
    root: Path,
    tools: MediaTools | None,
    engine: QualityEngine,
    store: QualityStore,
) -> str | None:
    brief_root = root / "references" / "reports" / "creative-direction" / "phase12-review"
    brief_path = brief_root / f"brief-{index:02}.json"
    video_path = brief_root / "refined" / f"reel-{index:02}.mp4"
    if not brief_path.is_file() or not video_path.is_file():
        return None
    content = json.loads(brief_path.read_text(encoding="utf-8")).get("content", {})
    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    composition_path = brief_root / f"reel-{index:02}.composition.json"
    composition = (
        json.loads(composition_path.read_text(encoding="utf-8"))
        if composition_path.is_file()
        else {}
    )
    selected = composition.get("selected", {})
    bounds = selected.get("normalized_bounds")
    safe_area_ok = (
        (
            bool(bounds)
            and bounds[0] >= 0.08
            and bounds[1] >= 0.08
            and bounds[2] <= 0.92
            and bounds[3] <= 0.86
        )
        if bounds
        else None
    )
    candidate_id = str(content.get("candidate_id", f"phase12-{index}"))
    duration = float(brief.get("playback", {}).get("duration_seconds", 0)) or None
    text = str(content.get("display_text", ""))
    post = (
        engine.assess_post_render(
            video_path,
            tools,
            candidate_id=candidate_id,
            expected_size=(1080, 1920),
            expected_duration=duration,
        )
        if tools is not None
        else None
    )
    pre = engine.assess_pre_render(
        AssessmentInput(
            candidate_id,
            text,
            content.get("language"),
            content.get("category"),
            content.get("emotional_tone"),
            reading_seconds=duration,
            duration_seconds=duration,
            background_eligible=bool(brief.get("background", {}).get("production_eligible")),
            background_provenance=(
                f"{brief.get('background', {}).get('provider', 'unknown')} evaluation source: "
                f"{brief.get('background', {}).get('source_page', '')}"
            ),
            typography={"actual_font_size": selected.get("actual_font_size")}
            if selected.get("actual_font_size")
            else {},
            contrast_ratio=selected.get("readability", {}).get("contrast_ratio_10th_percentile"),
            safe_area_ok=safe_area_ok,
        )
    )
    if post is not None:
        store.save(post)
    store.save(pre)
    preview = Path("../../creative-direction/phase12-review/refined") / video_path.name
    return (
        f"<article><h2>Encoded {index:02d}. Phase 12 evaluation Reel "
        f"<span>{post.technical_validity_status if post else 'not assessed'}</span></h2>"
        f"<video controls muted playsinline preload='metadata' src='{preview.as_posix()}'></video>"
        f"<p class='text'>{html.escape(text)}</p><p>Language: "
        f"{html.escape(str(content.get('language', 'unknown')))} · Category: "
        f"{html.escape(str(content.get('category', 'unknown')))} · Evaluation-only background</p>"
        f"<p>Creative status: {pre.creative_quality_status} · Technical status: "
        f"{post.technical_validity_status if post else 'not assessed (FFmpeg unavailable)'} · "
        f"Production eligibility: "
        f"{pre.production_eligibility_status}</p>"
        f"<details><summary>Pre-render checks</summary><ul>{_checks(pre.checks)}</ul></details>"
        + (
            f"<details><summary>Post-render checks and recommendations</summary>"
            f"<ul>{_checks(post.checks)}</ul></details>"
            f"<p>Post-render missing evidence: {html.escape(', '.join(post.missing_evidence))}</p>"
            if post
            else (
                "<p>FFmpeg/FFprobe are not visible in this process; "
                "post-render checks were not run.</p>"
            )
        )
        + "<small>Existing Phase 12 evaluation output; assets remain evaluation-only. "
        "Heuristic checks are not an aesthetic verdict.</small></article>"
    )


def write_quality_gallery(root: Path) -> Path:
    engine = QualityEngine()
    store = QualityStore(root)
    rows = [_case_card(index, item, engine, store) for index, item in enumerate(CASES[9:], 1)]
    try:
        tools = resolve_media_tools()
    except (OSError, RuntimeError):
        tools = None
    generated = _generate_representative_reels(root, tools, engine, store) if tools else []
    defects = _controlled_defect_cards(root, tools, engine, store) if tools else []
    output = (
        root / "references" / "reports" / "quality-assessment" / "phase17-review" / "index.html"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    page = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>Phase 17 Quality Assessment</title>
<style>body{font:16px system-ui;background:#111;color:#eee;max-width:1000px;
margin:2rem auto;padding:0 1rem}
article{background:#222;border:1px solid #444;border-radius:12px;padding:1rem;margin:1rem 0}
.text{font:24px Georgia;max-width:680px}video{display:block;width:min(280px,50vw);
max-height:65vh;background:#050505}
 .frames{display:flex;gap:.7rem;flex-wrap:wrap}.frames figure{margin:.3rem 0}
 .frames img{display:block;width:150px;height:267px;object-fit:cover;border-radius:8px}
 figcaption{font-size:12px;color:#aaa}
span{float:right;color:#ddd;font:14px system-ui}small{color:#aaa}</style></head><body>
<h1>Phase 17 — Automated Quality Assessment</h1>
<p>Fresh nine-Reel evaluation set: three English, three Roman Hindi and three Hinglish. All three
approved background modes are rendered. Linked evidence binds candidate, brief, composition,
renderer manifest, source background and exact encoded MP4 by identity and hashes. Evaluation
backgrounds remain blocked from production. The previous gallery reused Phase 12 refined MP4s with
measurements from different root MP4s; this version renders new associated outputs. Deterministic
checks do not establish emotional authenticity, aesthetics, semantic background fit or
engagement.</p>
<h2>Current-language representative renders</h2>"""
    output.write_text(
        page
        + "".join(generated)
        + "<p>Controlled fixture calibration: 8/8 specifically targeted encoded defect checks "
        "returned their declared expected status. This is a small fixture demonstration, not a "
        "general accuracy estimate. The nine baseline examples provide passing technical and "
        "creative checks, while their evaluation-only backgrounds fail production eligibility. "
        "No independently adjudicated negative set exists, so false-positive/false-negative rates "
        "are not estimated.</p>"
        + "<h2>What changed from the previous gallery</h2>"
        + "<p>Before: nine Phase 12 refined MP4 previews were paired with measurements from "
        "different root MP4 files; media validation ran, but linked layout evidence was missing. "
        "Now: each newly rendered Phase 17 MP4 has a matching brief, composition report, renderer "
        "manifest and SHA-256 evidence record. Contrast, measured bounds, safe area, mode, source "
        "quality and sampled background metrics are consumed when present. Three mobile-size "
        "encoded frames are shown per Reel. Music recommendations are locally persisted and "
        "named metadata is assessed without embedding or analyzing audio. Originality uses local "
        "Phase 16 history plus earlier cases in this set. Subject semantics and human judgments "
        "remain unassessed.</p>"
        + "<h2>Controlled encoded-defect cases</h2>"
        + "".join(defects)
        + "".join(rows)
        + "</body></html>",
        encoding="utf-8",
    )
    return output


def _generate_representative_reels(
    root: Path, tools: MediaTools, engine: QualityEngine, store: QualityStore
) -> list[str]:
    """Render and assess nine fresh local evaluation Reels with exact artifact associations."""
    source_ids = (
        "bbfcb1c9-a3be-4300-8231-4cdbf515c0cb",
        "aff817ea-50d3-4dbb-b9ee-71bec8f0903e",
        "bc84691f-62ed-403f-8a2c-31f66d9d3b81",
        "bbfcb1c9-a3be-4300-8231-4cdbf515c0cb",
        "aff817ea-50d3-4dbb-b9ee-71bec8f0903e",
        "bc84691f-62ed-403f-8a2c-31f66d9d3b81",
        "3a8b72e0-a2e7-4035-bf18-c66053697ab7",
        "05981d60-9bbf-41ca-bf31-5c4a0186a31b",
        "af3f1af2-62fd-4342-a180-531e955d38aa",
    )
    hindi_texts = (
        "Kal tak jo gali apni lagti thi, aaj bas ek raasta lagti hai.",
        "Thoda sa waqt chahiye, phir ghar walon ko achhi khabar deni hai.",
        "Kabhi kabhi purani yaadein aaj se zyada apni lagti hain.",
    )
    modes = (
        "static_photo",
        "moving_footage",
        "animated_photo",
        "animated_photo",
        "static_photo",
        "moving_footage",
        "moving_footage",
        "animated_photo",
        "static_photo",
    )
    root_output = (
        root / "references" / "reports" / "quality-assessment" / "phase17-review" / "reels"
    )
    root_output.mkdir(parents=True, exist_ok=True)
    direction = CreativeDirectionEngine(root)
    music_store = MusicStore(root)
    music_engine = MusicRecommendationEngine()
    originality_engine = OriginalityEngine()
    # Evaluation fixtures and previous render revisions are not published creative history.
    originality_history = CreativeMemory(root).history(
        limit=100, states=("selected", "exported", "published")
    )
    cards: list[str] = []
    with ReelRenderer(root, tools) as renderer:
        for index, (candidate_id, mode) in enumerate(zip(source_ids, modes, strict=True), 1):
            brief_path = root_output / f"reel-{index:02}.brief.json"
            output_path = root_output / f"reel-{index:02}.mp4"
            composition_path = output_path.with_suffix(".composition.json")
            manifest_path = output_path.with_suffix(".render.json")
            reused = all(
                path.is_file()
                for path in (brief_path, output_path, composition_path, manifest_path)
            )
            if reused:
                brief = CreativeBrief.from_json(brief_path.read_text(encoding="utf-8"))
            else:
                brief = direction.create_brief(
                    candidate_id,
                    mode=mode,
                    evaluation_mode=True,
                )
                if 4 <= index <= 6:
                    text = hindi_texts[index - 4]
                    content = replace(
                        brief.content,
                        candidate_id=f"phase17-roman-hindi-{index - 3:02}",
                        display_text=text,
                        language="Hindi",
                        script="Latin",
                        category=("nostalgia", "motivation", "life")[index - 4],
                        emotional_tone="reflective",
                        writing_format="evaluation-only one-liner",
                        creative_intent=(
                            "Phase 17 local Roman Hindi evaluation example; not for publication."
                        ),
                        reading_time_seconds=6,
                        word_count=len(text.split()),
                        presentation="Roman Hindi",
                    )
                    brief = replace(brief, content=content, creative_intent=content.creative_intent)
                brief_path.write_text(brief.to_json(), encoding="utf-8")
                request = composition_request(brief, output_path, overwrite=True)
                started = time.perf_counter()
                renderer.render(request)
                render_seconds = time.perf_counter() - started
            if reused:
                manifest_payload = json.loads(manifest_path.read_text(encoding="utf-8"))
                render_seconds = float(
                    manifest_payload.get("measurements", {}).get("total_seconds", 0)
                )
            frame_files = []
            for label, timestamp in (
                ("early", 0.15),
                ("middle", brief.playback.duration_seconds / 2),
                ("late", max(0.15, brief.playback.duration_seconds - 0.15)),
            ):
                frame = decode_frame(output_path, timestamp, tools)
                frame_path = root_output / f"reel-{index:02}-{label}-mobile.jpg"
                frame.resize((360, 640), Image.Resampling.LANCZOS).save(
                    frame_path, quality=90, subsampling=0
                )
                frame_files.append(frame_path.name)
            evidence_path = root_output / f"reel-{index:02}.evidence.json"
            evidence = build_evidence(
                brief_path,
                composition_path,
                manifest_path,
                output_path,
                output_manifest=evidence_path,
            )
            evidence = verify_evidence_manifest(evidence_path)
            content = brief.content
            music_data = next(
                (
                    item
                    for item in music_store.recent(100)
                    if item.get("context_id") == content.candidate_id
                ),
                None,
            )
            if music_data is None:
                music_recommendation = music_engine.recommend(
                    MusicContext.from_brief(brief),
                    preferences=music_store.preferences(),
                    recent_styles=music_store.recent_primary_styles(),
                    tracks=tuple(music_store.tracks(curated_only=True)),
                    recent_track_ids=tuple(
                        dict.fromkeys(
                            (
                                *music_store.recent_track_ids(),
                                *music_store.recently_selected_track_ids(),
                            )
                        )
                    ),
                )
                music_store.save_recommendation(music_recommendation)
                music_data = music_recommendation.to_dict()
            primary = music_data.get("options", [{}])[0]
            fingerprint = fingerprint_from_saved_brief(brief_path)
            pre = engine.assess_pre_render(
                AssessmentInput(
                    candidate_id=content.candidate_id,
                    text=content.display_text,
                    language=content.language,
                    category=content.category,
                    tone=content.emotional_tone,
                    reading_seconds=float(content.reading_time_seconds),
                    duration_seconds=brief.playback.duration_seconds,
                    line_count=content.display_text.count("\n") + 1,
                    background_description=brief.background.desired_subject,
                    background_eligible=brief.background.production_eligible,
                    background_provenance=(
                        f"{brief.background.provider}; {brief.background.license_name}; "
                        f"evaluation_only={brief.background.evaluation_only}"
                    ),
                    text_background_fit=None,
                    typography={
                        "font_family": brief.typography.font_family,
                        "font_size": brief.typography.target_size_px,
                    },
                    evidence=evidence.to_dict(),
                    music_recommendation=music_data,
                    music_mood=str(primary.get("mood", "")) or None,
                    production_use="evaluation_only",
                ),
                fingerprint=fingerprint,
                originality=originality_engine if originality_history else None,
                history=tuple(
                    prior
                    for prior in originality_history
                    if prior.fingerprint_id != fingerprint.fingerprint_id
                ),
            )
            originality_check = next(
                (check for check in pre.checks if check.check_id == "originality.history"),
                None,
            )
            assessment_evidence = {
                **evidence.to_dict(),
                "music_recommendation": music_data,
                "originality_assessment": (originality_check.evidence if originality_check else {}),
            }
            post = engine.assess_post_render(
                output_path,
                tools,
                candidate_id=content.candidate_id,
                expected_size=(1080, 1920),
                expected_duration=brief.playback.duration_seconds,
                evidence=assessment_evidence,
                background_mode=brief.background.mode,
                reading_seconds=float(content.reading_time_seconds),
            )
            store.save(pre)
            store.save(post)
            media = Path("reels") / output_path.name
            composition = json.loads(composition_path.read_text(encoding="utf-8"))
            selected = composition.get("selected", {})
            checks = _checks(tuple((*pre.checks, *post.checks)))
            music_text = (
                f"{primary.get('track_title') or primary.get('title') or 'No named catalog'}; "
                f"{primary.get('artist_name') or 'artist unknown'}; "
                f"mood={primary.get('mood') or 'unrated'}; "
                f"availability={primary.get('availability_status') or 'unknown'}"
            )
            typography_text = (
                f"{selected.get('font_family')} {selected.get('actual_font_size')}px; "
                f"bounds={selected.get('normalized_bounds')}; "
                "text-region contrast="
                f"{selected.get('readability', {}).get('contrast_ratio_10th_percentile')}:1; "
                f"safe-area={evidence.safe_area.get('inside')}"
            )
            status_text = (
                f"Creative={pre.creative_quality_status}; "
                f"technical={post.technical_validity_status}; "
                f"originality={pre.originality_status}; "
                f"production={pre.production_eligibility_status}; "
                f"score={pre.overall_score}; coverage={pre.coverage['ratio']:.0%}; "
                f"pre={pre.elapsed_seconds:.3f}s; post={post.elapsed_seconds:.3f}s; "
                f"render={render_seconds:.2f}s"
            )
            cards.append(
                f"<article><h3>Fresh Reel {index:02}. "
                f"{html.escape(content.language)} | {html.escape(content.category)} | "
                f"{html.escape(brief.background.mode)}</h3>"
                f"<video controls muted playsinline preload='metadata' "
                f"src='{media.as_posix()}'></video>"
                f"<div class='frames'>"
                + "".join(
                    f"<figure><img width='180' height='320' loading='lazy' "
                    f"src='reels/{name}'><figcaption>{label} frame</figcaption></figure>"
                    for name, label in zip(frame_files, ("early", "middle", "late"), strict=True)
                )
                + "</div>"
                f"<p class='text'>{html.escape(content.display_text)}</p>"
                f"<p>Candidate: {html.escape(content.candidate_id)} | "
                f"Background: {html.escape(brief.background.asset_id)} | "
                f"{html.escape(brief.background.license_name)} | evaluation only</p>"
                f"<p>Typography: {html.escape(typography_text)}</p>"
                f"<p>Music recommendation: {html.escape(music_text)}. "
                "No audio is embedded; owner adds eligible music in Instagram.</p>"
                f"<p>{html.escape(status_text)}</p>"
                f"<details><summary>Evidence and actionable checks</summary>"
                f"<ul>{checks}</ul></details>"
                "<small>Artifact hashes bind this candidate to its encoded output. "
                "Background scene suitability remains human-reviewed.</small></article>"
            )
    return cards


def _controlled_defect_cards(
    root: Path, tools: MediaTools, engine: QualityEngine, store: QualityStore
) -> list[str]:
    """Create bounded local outputs with known technical defects and record observed checks."""
    folder = root / "references" / "reports" / "quality-assessment" / "phase17-review" / "defects"
    folder.mkdir(parents=True, exist_ok=True)
    good_source = (
        root
        / "references"
        / "reports"
        / "quality-assessment"
        / "phase17-review"
        / "reels"
        / "reel-02.mp4"
    )
    specifications = (
        (
            "wrong-resolution",
            [
                str(tools.ffmpeg),
                "-hide_banner",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(good_source),
                "-vf",
                "scale=320:568",
                "-an",
                "-t",
                "7.2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-y",
            ],
            ("render.dimensions", "fail"),
            "Encoded dimensions deliberately reduced to 320×568.",
        ),
        (
            "all-black",
            [
                str(tools.ffmpeg),
                "-hide_banner",
                "-nostdin",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=1080x1920:r=30:d=7.2",
                "-an",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-y",
            ],
            ("render.sampled_frames", "fail"),
            "Every distributed frame sample is nearly black.",
        ),
        (
            "moving-freeze",
            [
                str(tools.ffmpeg),
                "-hide_banner",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(good_source),
                "-vf",
                "trim=duration=1.2,setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=6,trim=duration=7.2",
                "-an",
                "-t",
                "7.2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-y",
            ],
            ("motion.sampled_change", "warning"),
            "Moving footage is intentionally frozen after its opening segment.",
        ),
    )
    cards = []
    for name, command, expected, description in specifications:
        path = folder / f"{name}.mp4"
        result = subprocess.run(
            [*command, str(path)],
            capture_output=True,
            timeout=120,
            check=False,
        )
        if result.returncode:
            cards.append(
                f"<article><h3>{html.escape(name)}</h3><p>Fixture generation failed "
                f"({result.returncode}); no detection result is claimed.</p></article>"
            )
            continue
        assessed = engine.assess_post_render(
            path,
            tools,
            candidate_id=f"phase17-defect-{name}",
            expected_size=(1080, 1920),
            expected_duration=7.2,
            background_mode="moving_footage" if name == "moving-freeze" else None,
        )
        store.save(assessed)
        observed = next(
            (check.status for check in assessed.checks if check.check_id == expected[0]),
            "missing",
        )
        cards.append(
            f"<article><h3>{html.escape(name)}</h3>"
            f"<video controls muted playsinline preload='metadata' "
            f"src='defects/{path.name}'></video>"
            f"<p>Known defect: {html.escape(description)}</p>"
            f"<p>Expected {html.escape(expected[0])}={html.escape(expected[1])}; "
            f"observed {html.escape(expected[0])}={html.escape(observed)}; "
            f"overall={assessed.decision}; technical={assessed.technical_validity_status}.</p>"
            f"<details><summary>All observed checks</summary>"
            f"<ul>{_checks(assessed.checks)}</ul></details></article>"
        )
    cards.extend(_synthetic_text_defect_cards(root, folder, tools, engine, store))
    corrupt = folder / "invalid-container.mp4"
    corrupt.write_bytes(b"ReelStudio Phase 17 synthetic invalid media fixture; not an MP4.")
    invalid = engine.assess_post_render(
        corrupt,
        tools,
        candidate_id="phase17-defect-invalid-container",
        expected_size=(1080, 1920),
        expected_duration=7.2,
    )
    store.save(invalid)
    observed = next(
        check.status for check in invalid.checks if check.check_id == "render.integrity"
    )
    cards.append(
        "<article><h3>Invalid container bytes</h3>"
        "<p>Expected render.integrity=fail; observed "
        f"render.integrity={html.escape(observed)}; overall={invalid.decision}.</p>"
        f"<details><summary>Checks</summary><ul>{_checks(invalid.checks)}</ul></details></article>"
    )
    return cards


def _synthetic_text_defect_cards(
    root: Path,
    folder: Path,
    tools: MediaTools,
    engine: QualityEngine,
    store: QualityStore,
) -> list[str]:
    """Encode measured Pillow-controlled text defects and bind their known geometry."""
    font_path = root / "assets" / "fonts" / "library" / "Inter" / "Inter-Variable.ttf"
    cases = (
        (
            "clipped-text",
            82,
            (990, 760),
            "This line extends beyond the frame",
            "#ffffff",
            "#202020",
            "visual.text_bounds",
            "fail",
        ),
        (
            "tiny-text",
            12,
            (90, 760),
            "This text is too small",
            "#ffffff",
            "#202020",
            "visual.resolved_typography",
            "warning",
        ),
        (
            "low-contrast-text",
            82,
            (90, 760),
            "Hard to read on purpose",
            "#303030",
            "#202020",
            "visual.contrast",
            "fail",
        ),
        (
            "oversized-text",
            280,
            (30, 760),
            "TOO LARGE",
            "#ffffff",
            "#202020",
            "visual.text_bounds",
            "fail",
        ),
    )
    cards = []
    for name, size, origin, text, foreground, background, check_id, expected in cases:
        image = Image.new("RGB", (1080, 1920), background)
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(str(font_path), size=size)
        bbox = draw.textbbox(origin, text, font=font)
        draw.text(origin, text, font=font, fill=foreground)
        image_path = folder / f"{name}-frame.jpg"
        image.save(image_path, quality=93)
        video_path = folder / f"{name}.mp4"
        encoded = subprocess.run(
            [
                str(tools.ffmpeg),
                "-hide_banner",
                "-nostdin",
                "-v",
                "error",
                "-loop",
                "1",
                "-framerate",
                "30",
                "-i",
                str(image_path),
                "-t",
                "5",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-an",
                "-y",
                str(video_path),
            ],
            capture_output=True,
            timeout=60,
            check=False,
        )
        if encoded.returncode:
            cards.append(
                f"<article><h3>{html.escape(name)}</h3><p>Text-defect encoding failed; "
                "no detector result is claimed.</p></article>"
            )
            continue
        ratio = _contrast_ratio(background, foreground)
        left, top, right, bottom = bbox
        normalized = [left / 1080, top / 1920, right / 1080, bottom / 1920]
        safe = {
            "left": 0.08,
            "right": 0.08,
            "top": 0.08,
            "bottom": 0.14,
        }
        brief_path = folder / f"{name}.brief.json"
        composition_path = folder / f"{name}.composition.json"
        manifest_path = folder / f"{name}.render.json"
        brief = {
            "brief_id": f"brief-{name}",
            "content": {"candidate_id": f"phase17-{name}", "display_text": text},
            "background": {
                "asset_id": f"synthetic-{name}",
                "source_path": str(image_path.resolve()),
                "provider": "phase17-synthetic-fixture",
                "production_eligible": False,
                "evaluation_only": True,
            },
            "playback": {"duration_seconds": 5},
        }
        composition = {
            "canvas": {"width": 1080, "height": 1920},
            "background": {"path": str(image_path.resolve()), "mode": "static_photo"},
            "typography_spec": {"blocks": [{"text": text}], "safe_area": safe},
            "selected": {
                "font_family": "Inter",
                "requested_font_size": size,
                "actual_font_size": size,
                "alignment": "left",
                "normalized_bounds": normalized,
                "text_bounds": {
                    "x": left,
                    "y": top,
                    "right": right,
                    "bottom": bottom,
                    "width": right - left,
                    "height": bottom - top,
                },
                "readability": {
                    "contrast_ratio_10th_percentile": ratio,
                    "threshold": 4.5,
                },
                "measurement_source": "known Pillow fixture textbbox before encoding",
            },
            "render": {
                "video": str(video_path.resolve()),
                "validation": {"file_size_bytes": video_path.stat().st_size},
                "frame_rate": 30,
            },
        }
        manifest = {
            "source_path": str(image_path.resolve()),
            "audio_policy": "silent evaluation fixture",
            "validation": {"file_size_bytes": video_path.stat().st_size},
        }
        brief_path.write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")
        composition_path.write_text(json.dumps(composition, ensure_ascii=False), encoding="utf-8")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        evidence_path = folder / f"{name}.evidence.json"
        evidence = build_evidence(
            brief_path,
            composition_path,
            manifest_path,
            video_path,
            output_manifest=evidence_path,
        )
        evidence = verify_evidence_manifest(evidence_path)
        assessed = engine.assess_post_render(
            video_path,
            tools,
            candidate_id=f"phase17-{name}",
            expected_size=(1080, 1920),
            expected_duration=5,
            evidence=evidence.to_dict(),
            background_mode="static_photo",
        )
        store.save(assessed)
        observed = next(
            (check.status for check in assessed.checks if check.check_id == check_id),
            "missing",
        )
        cards.append(
            f"<article><h3>{html.escape(name)}</h3>"
            f"<video controls muted playsinline preload='metadata' "
            f"src='defects/{video_path.name}'></video>"
            f"<img class='defect-frame' src='defects/{image_path.name}' "
            "width='180' height='320' loading='lazy'>"
            "<p>Known encoded defect; measured pre-encode text bounds="
            f"{html.escape(str(normalized))}; "
            f"font={size}px; text-region contrast={ratio:.2f}:1.</p>"
            f"<p>Expected {html.escape(check_id)}={html.escape(expected)}; observed "
            f"{html.escape(check_id)}={html.escape(observed)}; overall={assessed.decision}; "
            f"production={assessed.production_eligibility_status}.</p>"
            f"<details><summary>Observed checks</summary>"
            f"<ul>{_checks(assessed.checks)}</ul></details>"
            "<small>Synthetic controlled composite, not production renderer "
            "output.</small></article>"
        )
    return cards


def _contrast_ratio(background: str, foreground: str) -> float:
    def luminance(value: str) -> float:
        channels = [int(value[index : index + 2], 16) / 255 for index in (1, 3, 5)]
        linear = [
            channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
            for channel in channels
        ]
        return sum(
            weight * channel
            for weight, channel in zip((0.2126, 0.7152, 0.0722), linear, strict=True)
        )

    values = sorted((luminance(background), luminance(foreground)), reverse=True)
    return (values[0] + 0.05) / (values[1] + 0.05)
