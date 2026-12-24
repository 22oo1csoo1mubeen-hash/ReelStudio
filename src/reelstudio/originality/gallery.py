"""Private synthetic originality and diversity review gallery."""

from __future__ import annotations

import html
import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import quote

from reelstudio.originality.engine import OriginalityEngine
from reelstudio.originality.fingerprinting import (
    fingerprint_background_file,
    fingerprint_from_record,
)
from reelstudio.originality.models import (
    BackgroundFingerprint,
    ContentFingerprint,
    CreativeFingerprint,
    MusicFingerprint,
    TypographyFingerprint,
)


def _fixture(
    key: str,
    text: str,
    *,
    lang: str = "English",
    concept: str | None = None,
    category: str = "friendship",
    background: BackgroundFingerprint | None = None,
    typography: TypographyFingerprint | None = None,
    music: MusicFingerprint | None = None,
    concept_id: str | None = None,
) -> CreativeFingerprint:
    return CreativeFingerprint(
        fingerprint_id=key,
        provenance="synthetic",
        content=ContentFingerprint(
            text=text,
            language=lang,
            script="Latin",
            category=category,
            emotional_tone="reflective",
            concept=concept,
            concept_id=concept_id,
            structure="one-line observation",
        ),
        background=background or BackgroundFingerprint(),
        typography=typography or TypographyFingerprint(),
        music=music or MusicFingerprint(),
    )


def gallery_cases(project_root: Path | None = None) -> list[dict[str, Any]]:
    same_bg = BackgroundFingerprint(
        asset_id="synthetic-rain-01",
        sha256="a" * 64,
        background_type="video",
        scene_category="rain window",
        atmosphere="quiet",
        production_eligible=False,
    )
    resized_bg = BackgroundFingerprint(
        asset_id="renamed-resized",
        perceptual_hash="0123456789abcdef",
        background_type="photo",
        scene_category="rain window",
        atmosphere="quiet",
        production_eligible=False,
    )
    rain_similar = BackgroundFingerprint(
        asset_id="different-rain-scene",
        perceptual_hash="0123456789abcdee",
        background_type="photo",
        scene_category="rain window",
        atmosphere="quiet",
        production_eligible=False,
    )
    centered = TypographyFingerprint(
        font_family="Cormorant Garamond",
        font_category="serif",
        size_category="medium",
        alignment="center",
        placement="lower center",
        line_structure="two lines",
    )
    music_a = MusicFingerprint(track_id="apple-in-10001", artist="A. Singer", mood="melancholic")
    music_b = MusicFingerprint(track_id="apple-in-10002", artist="B. Singer", mood="hopeful")
    cases = [
        (
            "Exact text, punctuation changed",
            _fixture("exact-a", "We still talk about that day!"),
            _fixture("exact-b", "we still talk about that day"),
        ),
        (
            "Near duplicate, small substitution",
            _fixture("near-a", "I miss the quiet talks we shared after every long day."),
            _fixture("near-b", "I miss those quiet talks we shared after each long day."),
        ),
        (
            "Same concept, distinct wording",
            _fixture(
                "concept-a",
                "We used to talk every night; now I barely know your day.",
                concept="used to talk; now separated",
            ),
            _fixture(
                "concept-b",
                "Once we shared every little update, now conversations have stopped.",
                concept="used to talk; now separated",
            ),
        ),
        (
            "English to Roman Hindi concept",
            _fixture(
                "cross-en", "We used to talk every night; now we barely speak.", lang="English"
            ),
            _fixture(
                "cross-hi", "Pehle roz baat hoti thi, ab mushkil se baat hoti hai.", lang="Hindi"
            ),
        ),
        (
            "Roman Hindi spelling variation",
            _fixture("roman-a", "Pyaar mein thoda sukoon milta hai.", lang="Hindi"),
            _fixture("roman-b", "Pyar me thoda sukun milta hai", lang="Hindi"),
        ),
        (
            "Different idea, same category",
            _fixture("distinct-a", "I remember your laugh on the train home."),
            _fixture("distinct-b", "Real friends make silence comfortable."),
        ),
        (
            "Exact background bytes, renamed",
            _fixture("asset-a", "Some original words", background=same_bg),
            _fixture("asset-b", "Another original thought", background=same_bg),
        ),
        (
            "Resized image perceptual match",
            _fixture("phash-a", "A new thought", background=resized_bg),
            _fixture("phash-b", "Another new thought", background=rain_similar),
        ),
        (
            "Near-similar atmosphere, different assets",
            _fixture(
                "mood-a",
                "A new thought",
                background=BackgroundFingerprint(
                    asset_id="rain-a",
                    scene_category="rain window",
                    atmosphere="quiet",
                    production_eligible=False,
                ),
            ),
            _fixture(
                "mood-b",
                "Different thought",
                background=BackgroundFingerprint(
                    asset_id="rain-b",
                    scene_category="rain window",
                    atmosphere="quiet",
                    production_eligible=False,
                ),
            ),
        ),
        (
            "Repeated typography",
            _fixture("type-a", "One distinct line", typography=centered),
            _fixture("type-b", "A different distinct line", typography=centered),
        ),
        (
            "Repeated music suggestion",
            _fixture("music-a", "First original idea", music=music_a),
            _fixture("music-b", "Second original idea", music=music_a),
        ),
        (
            "Different songs and artists",
            _fixture("music-c", "First idea", music=music_a),
            _fixture("music-d", "Another idea", music=music_b),
        ),
        (
            "Repeated combined creative pattern",
            _fixture(
                "combo-a", "A quiet thought", background=same_bg, typography=centered, music=music_a
            ),
            _fixture(
                "combo-b",
                "A separate quiet thought",
                background=same_bg,
                typography=centered,
                music=music_a,
            ),
        ),
        (
            "Aesthetic consistency, distinct concepts",
            _fixture(
                "aesthetic-a",
                "I saved your voice note for a difficult day.",
                concept_id="comfort-saved-note",
                background=BackgroundFingerprint(scene_category="warm indoor", atmosphere="gentle"),
                typography=centered,
            ),
            _fixture(
                "aesthetic-b",
                "The old route still feels like home.",
                concept_id="familiar-route",
                background=BackgroundFingerprint(scene_category="warm indoor", atmosphere="gentle"),
                typography=centered,
            ),
        ),
        (
            "Unknown metadata stays unknown",
            _fixture("unknown-a", "A real little moment."),
            _fixture("unknown-b", "Something else entirely."),
        ),
        (
            "Same category is not duplicate",
            _fixture("love-a", "Love is also being listened to.", category="love"),
            _fixture("love-b", "I choose the person who feels like peace.", category="love"),
        ),
        (
            "Potential perspective repetition",
            _fixture(
                "pov-a", "POV: Someone remembers your small detail.", concept="being remembered"
            ),
            _fixture(
                "pov-b",
                "A person recalls the thing you said months ago.",
                concept="being remembered",
            ),
        ),
        (
            "Humor structure remains distinct",
            _fixture("humour-a", "We made a plan and forgot the budget.", category="humor"),
            _fixture(
                "humour-b", "My alarm and I are in a long-term disagreement.", category="humor"
            ),
        ),
    ]
    engine = OriginalityEngine()
    selected_indices = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12)
    selected_cases = [cases[index] for index in selected_indices]
    expected = {
        "Exact text, punctuation changed": "reject",
        "Near duplicate, small substitution": "warning",
        "Same concept, distinct wording": "warning",
        "English to Roman Hindi concept": "warning",
        "Roman Hindi spelling variation": "review_required",
        "Different idea, same category": "pass",
        "Exact background bytes, renamed": "warning",
        "Resized image perceptual match": "warning",
        "Near-similar atmosphere, different assets": "pass",
        "Repeated typography": "warning",
        "Repeated music suggestion": "warning",
        "Repeated combined creative pattern": "warning",
    }
    results = []
    for index, (title, candidate, prior) in enumerate(selected_cases, 1):
        result = engine.evaluate(candidate, [prior]).to_dict()
        results.append(
            {
                "index": index,
                "title": title,
                "candidate": candidate,
                "prior": prior,
                "result": result,
                "expected": expected[title],
                "fixture_match": result["decision"] == expected[title],
                "preview": None,
                "fixture_type": "synthetic fixture; no production background",
            }
        )
    if project_root is None:
        return results
    brief_dir = project_root / "references" / "reports" / "creative-direction" / "phase12-review"
    target_dir = (
        project_root / "references" / "reports" / "originality-diversity" / "phase16-review"
    )
    history: list[CreativeFingerprint] = []
    for brief_path in sorted(brief_dir.glob("brief-*.json"))[:8]:
        try:
            brief = json.loads(brief_path.read_text(encoding="utf-8"))
            content = dict(brief.get("content", {}))
            bg = dict(brief.get("background", {}))
            ty = dict(brief.get("typography", {}))
            source_path = Path(str(bg.get("source_path", "")))
            bg_record: dict[str, Any] = {
                "asset_id": bg.get("asset_id"),
                "provider": bg.get("provider"),
                "provider_asset_id": bg.get("asset_id"),
                "background_type": bg.get("mode"),
                "scene_category": bg.get("desired_subject"),
                "atmosphere": bg.get("atmosphere"),
                "motion": bg.get("mode"),
                "production_eligible": bool(bg.get("production_eligible", False)),
            }
            if source_path.is_file():
                bg_record = fingerprint_background_file(
                    source_path,
                    asset_id=str(bg.get("asset_id", source_path.name)),
                    provider=str(bg.get("provider", "unknown")),
                    provider_asset_id=str(bg.get("asset_id", "")) or None,
                    background_type=str(bg.get("mode", "unknown")),
                    scene_category=str(bg.get("desired_subject", "")) or None,
                    atmosphere=str(bg.get("atmosphere", "")) or None,
                    motion=str(bg.get("mode", "unknown")),
                    production_eligible=bool(bg.get("production_eligible", False)),
                ).__dict__
            record = {
                **content,
                "candidate_id": content.get("candidate_id", brief.get("brief_id", brief_path.stem)),
                "format": content.get("writing_format", "unknown"),
                "creative_intent": brief.get("creative_intent"),
            }
            fingerprint = fingerprint_from_record(
                record,
                background=bg_record,
                typography={
                    "font_family": ty.get("font_family"),
                    "font_category": ty.get("style"),
                    "size_category": (
                        "small"
                        if int(ty.get("target_size_px", 0) or 0) < 54
                        else "medium"
                        if int(ty.get("target_size_px", 0) or 0) < 84
                        else "large"
                    ),
                    "weight": str(ty.get("font_weight", "unknown")),
                    "alignment": ty.get("alignment"),
                    "placement": ty.get("preferred_anchor"),
                    "line_structure": ty.get("line_breaking"),
                },
                provenance="evaluation",
            )
            result = engine.evaluate(fingerprint, history)
            prior = (
                history[-1]
                if history
                else _fixture("phase12-history-empty", "No earlier candidate in this subset.")
            )
            history.append(fingerprint)
            preview = (
                quote(Path(os.path.relpath(source_path, target_dir)).as_posix(), safe="/._-")
                if source_path.is_file()
                else None
            )
            results.append(
                {
                    "index": len(results) + 1,
                    "title": f"Saved Phase 12 evaluation · {fingerprint.fingerprint_id[:12]}",
                    "candidate": fingerprint,
                    "prior": prior,
                    "result": result.to_dict(),
                    "expected": "manual review; no adjudicated ground truth",
                    "fixture_match": None,
                    "preview": preview,
                    "source": {
                        key: bg.get(key)
                        for key in (
                            "provider",
                            "creator",
                            "source_page",
                            "license_name",
                            "license_url",
                            "production_eligible",
                            "dimensions",
                        )
                    },
                    "fixture_type": "actual Phase 12 brief; private evaluation-only background",
                }
            )
        except (OSError, TypeError, ValueError, json.JSONDecodeError):
            continue
    return results[:20]


def write_phase16_gallery(project_root: Path) -> Path:
    target = (
        project_root
        / "references"
        / "reports"
        / "originality-diversity"
        / "phase16-review"
        / "index.html"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    cards: list[str] = []
    for item in gallery_cases(project_root):
        candidate = item["candidate"]
        prior = item["prior"]
        result = item["result"]
        signals = [signal for match in result["matches"] for signal in match["signals"]]
        signal_html = (
            "".join(
                f"<li><b>{html.escape(signal['dimension'])}</b> {signal['score']:.2f} · "
                f"{html.escape(signal['confidence'])}: {html.escape(signal['reason'])}</li>"
                for signal in signals
            )
            or "<li>No detected match. Similarity limits remain.</li>"
        )
        guidance_html = "".join(f"<li>{html.escape(value)}</li>" for value in result["guidance"])
        source = item.get("source", {})
        source_page = str(source.get("source_page") or "")
        license_url = str(source.get("license_url") or "")
        dimensions = source.get("dimensions")
        source_links = ""
        if source_page.startswith("https://"):
            source_links += (
                f"<a rel='noreferrer' href='{html.escape(source_page, quote=True)}'>"
                "Source page</a> "
            )
        if license_url.startswith("https://"):
            source_links += (
                f"<a rel='noreferrer' href='{html.escape(license_url, quote=True)}'>"
                "License details</a>"
            )
        if item.get("preview") and str(item["preview"]).casefold().endswith(".mp4"):
            preview_html = (
                f"<video controls muted playsinline preload='metadata' "
                f"src='{item['preview']}'></video>"
            )
        elif item.get("preview"):
            preview_html = (
                f"<img loading='lazy' src='{item['preview']}' alt='Evaluation-only background'>"
            )
        else:
            preview_html = "<p>No associated local preview is available.</p>"
        preview_card = (
            "<div class='preview'><h3>Evaluation background</h3>"
            f"{preview_html}"
            f"<p>Provider: {html.escape(str(source.get('provider') or 'unknown'))}; "
            f"creator: {html.escape(str(source.get('creator') or 'unknown'))}; "
            f"license: {html.escape(str(source.get('license_name') or 'unknown'))}. "
            f"Dimensions: {html.escape(str(dimensions or 'unknown'))}. {source_links} "
            "Private evaluation only. It is not approved for production.</p></div>"
        )
        fingerprint_summary = (
            f"language/script: {candidate.content.language or 'unknown'}/"
            f"{candidate.content.script or 'unknown'}; concept: "
            f"{candidate.content.concept_id or candidate.content.concept or 'unknown'}; "
            f"background: {candidate.background.background_type or 'unknown'} / "
            f"{candidate.background.scene_category or 'unknown'} / "
            f"{candidate.background.atmosphere or 'unknown'}; typography: "
            f"{candidate.typography.font_family or 'unknown'} / "
            f"{candidate.typography.size_category or 'unknown'} / "
            f"{candidate.typography.alignment or 'unknown'} / "
            f"{candidate.typography.placement or 'unknown'}; music: "
            f"{candidate.music.track_id or 'unknown'} / {candidate.music.artist or 'unknown'}"
        )
        expectation = item.get("expected", "not independently labeled")
        cards.append(
            f"<article><p class='label'>Case {item['index']:02} · "
            f"{html.escape(item['fixture_type'])}</p>"
            f"<h2>{html.escape(item['title'])}</h2><div class='pair'>"
            f"<section><h3>Candidate</h3><p>{html.escape(candidate.content.text)}</p>"
            f"<small>{html.escape(candidate.content.language or 'unknown')} · "
            f"{html.escape(candidate.content.category or 'category unknown')}</small></section>"
            f"<section><h3>Compared item</h3><p>{html.escape(prior.content.text)}</p>"
            f"<small>Compared item: {html.escape(prior.fingerprint_id)}</small></section></div>"
            f"<p><b>Fingerprint</b> {html.escape(fingerprint_summary)}</p>"
            f"{preview_card}"
            f"<div class='decision'><b>Expected: {html.escape(str(expectation))}</b> · "
            f"<b>Observed: {html.escape(result['decision'])}</b> · "
            f"diversity soft penalty {result['diversity']['soft_penalty']:.2f}</div>"
            f"<h3>Signals</h3><ul>{signal_html}</ul><h3>Variation guidance</h3>"
            f"<ul>{guidance_html or '<li>No specific change suggested.</li>'}</ul></article>"
        )
    target.write_text(
        "<!doctype html><html lang='en'><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>Phase 16 Originality and Diversity Review</title><style>"
        "body{font:16px/1.55 system-ui;max-width:1100px;margin:2rem auto;"
        "padding:0 1rem;background:#f5f3ef;color:#25231f}"
        "header,article{background:#fff;padding:1.3rem 1.5rem;margin:1rem 0;"
        "border-radius:14px}h1{font-family:Georgia}h2{margin:.3rem 0}"
        ".label,small{color:#716c62}.pair{display:grid;"
        "grid-template-columns:1fr 1fr;gap:1rem}.pair section{background:#faf9f6;"
        "padding:1rem;border-radius:10px}.preview video,.preview img{display:block;"
        "width:min(100%,360px);max-height:640px;object-fit:contain;background:#24211d}"
        ".decision{padding:.7rem;"
        "background:#e9e4da;border-radius:8px}@media(max-width:650px){"
        ".pair{grid-template-columns:1fr}}</style>"
        "<body><header><h1>Originality &amp; creative diversity</h1>"
        "<p>Up to 20 cases combine twelve synthetic fixtures with up to eight saved Phase 12 "
        "evaluation briefs. These illustrate local lexical, "
        "explicit-concept, identity and supplied perceptual-hash checks—not semantic "
        "understanding, plagiarism findings, worldwide uniqueness, copyright clearance "
        "or production eligibility. No private reference text or media is shown.</p></header>"
        + "".join(cards)
        + "</body></html>",
        encoding="utf-8",
    )
    return target
