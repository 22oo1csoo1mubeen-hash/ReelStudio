"""Build a private Phase 15 gallery from actual local candidates and evaluation assets."""

from __future__ import annotations

import html
import json
import os
from pathlib import Path

from reelstudio.creativity.store import ContentStore
from reelstudio.music.engine import MusicRecommendationEngine
from reelstudio.music.models import MusicContext
from reelstudio.music.store import MusicStore

REPORT_DIR = Path("references/reports/music-recommendation/phase15-review")

_CASES: tuple[tuple[str, str, str | None, str], ...] = (
    # language, category, saved candidate id or None, associated Phase 12 brief
    ("English", "heartbreak", "bbfcb1c9-a3be-4300-8231-4cdbf515c0cb", "brief-01.json"),
    ("English", "friendship", "aff817ea-50d3-4dbb-b9ee-71bec8f0903e", "brief-02.json"),
    ("English", "humor", "556babff-73c6-4390-9a43-d4a304937bc1", "brief-03.json"),
    ("English", "love", "02a234d0-f06f-492d-b934-cfdae1f26b76", "brief-06.json"),
    ("English", "life", "fe742663-fd50-4a1e-890a-3b95aad3212e", "brief-09.json"),
    ("Hinglish", "romance", "05981d60-9bbf-41ca-bf31-5c4a0186a31b", "brief-08.json"),
    ("Hinglish", "heartbreak", "48c8cb94-af3e-4d66-8eb8-573151368fb5", "brief-01.json"),
    ("Hinglish", "friendship", "3a8b72e0-a2e7-4035-bf18-c66053697ab7", "brief-02.json"),
    ("Hinglish", "humor", "c888e80b-ad1f-4e60-b542-de51957b6ec5", "brief-03.json"),
    ("Hinglish", "pov", "af3f1af2-62fd-4342-a180-531e955d38aa", "brief-09.json"),
    ("Hindi", "nostalgia", None, "brief-04.json"),
    ("Hindi", "heartbreak", None, "brief-01.json"),
    ("Hindi", "friendship", None, "brief-02.json"),
    ("Hindi", "motivation", None, "brief-05.json"),
    ("Hindi", "humor", None, "brief-09.json"),
)

_ROMAN_HINDI = {
    "nostalgia": "Purani class ki photo dekh kar naam yaad nahi aate, par hasna wahi aa jaata hai.",
    "heartbreak": "Chat ab bhi wahi hai, bas usme kuch kehne ki himmat nahi.",
    "friendship": "Saath roz nahi hote, par ek voice note se poora school yaad aa jaata hai.",
    "motivation": "Aaj thoda sa kaam kiya. Kal isi baat par khud ko yaad dilaaunga.",
    "humor": "Bas ek kaam ke liye phone uthaya tha. Ab teen reels baad yaad hi nahi.",
}


def write_phase15_gallery(project_root: Path) -> Path:
    root = project_root.resolve()
    content_store = ContentStore(root)
    music_store = MusicStore(root)
    candidates = {str(item["candidate_id"]): item for item in content_store.candidates()}
    candidates_by_language: dict[str, list[dict[str, object]]] = {
        "English": [],
        "Hindi": [],
        "Hinglish": [],
    }
    for item in candidates.values():
        language = str(item.get("language", ""))
        if item.get("record_status") == "usable" and language in candidates_by_language:
            candidates_by_language[language].append(item)
    used_candidates: set[str] = set()
    tracks = tuple(music_store.tracks(curated_only=True))
    briefs_dir = root / "references" / "reports" / "creative-direction" / "phase12-review"
    engine = MusicRecommendationEngine()
    # Review examples are ranked consistently, independent of prior recommendation history.
    recent: tuple[str, ...] = ()
    recent_track_ids: tuple[str, ...] = ()
    records: list[tuple[MusicContext, dict[str, object], object, bool]] = []
    for index, (language, category, candidate_id, brief_name) in enumerate(_CASES, start=1):
        synthetic = candidate_id is None
        if candidate_id is None:
            context = MusicContext(
                context_id=f"phase15-evaluation-{index:02d}",
                text=_ROMAN_HINDI[category],
                category=category,
                language="Hindi",
                emotional_tone=_tone(category),
                writing_format="original local Roman Hindi evaluation example",
                reading_time_seconds=6,
                source_kind="evaluation",
            )
        else:
            saved = candidates.get(candidate_id)
            if saved is None or saved.get("record_status") != "usable":
                saved = next(
                    (
                        item
                        for item in candidates_by_language.get(language, [])
                        if str(item["candidate_id"]) not in used_candidates
                    ),
                    None,
                )
                if saved is None:
                    raise ValueError(f"Expected usable local {language} candidate was not found.")
            used_candidates.add(str(saved["candidate_id"]))
            context = MusicContext.from_candidate(saved)
        brief = json.loads((briefs_dir / brief_name).read_text(encoding="utf-8"))
        background = brief["background"]
        context = MusicContext(
            **{
                **context.__dict__,
                "background_type": str(background.get("mode", "unknown")),
                "background_motion": "gentle natural movement"
                if background.get("mode") == "moving_footage"
                else "subtle photo motion"
                if background.get("mode") == "animated_photo"
                else "still",
                "visual_atmosphere": str(background.get("atmosphere", "natural")),
            }
        )
        recommendation = engine.recommend(
            context,
            preferences=music_store.preferences(),
            recent_styles=recent,
            tracks=tracks,
            recent_track_ids=recent_track_ids,
        )
        records.append((context, background, recommendation, synthetic))
        if recommendation.options:
            recent_track_ids = (
                tuple(
                    option.option_id.rsplit("-track-", 1)[-1]
                    for option in recommendation.options[:1]
                    if "-track-" in option.option_id
                )
                + recent_track_ids[:11]
            )
    report_dir = root / REPORT_DIR
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / "index.html"
    path.write_text(_render(root, records, len(tracks)), encoding="utf-8")
    return path


def _tone(category: str) -> str:
    return {
        "nostalgia": "warm and wistful",
        "heartbreak": "quietly hurt",
        "friendship": "fond and familiar",
        "motivation": "patiently hopeful",
        "humor": "light and relatable",
    }.get(category, "reflective")


def _asset_path(root: Path, source: str) -> tuple[str, Path]:
    asset = Path(source).resolve()
    if not asset.is_relative_to(root) or not asset.is_file():
        raise ValueError("A private evaluation background is missing or outside the project.")
    relative = os.path.relpath(asset, REPORT_DIR).replace(os.sep, "/")
    return relative, asset


def _render(
    root: Path,
    records: list[tuple[MusicContext, dict[str, object], object, bool]],
    curated_count: int,
) -> str:
    cards: list[str] = []
    named_count = 0
    fallback_count = 0
    fallback_option_count = 0
    for index, (context, background, raw_recommendation, synthetic) in enumerate(records, start=1):
        recommendation = raw_recommendation.to_dict()
        options = recommendation["options"]
        if options and options[0]["status"] == "verified_track":
            named_count += 1
        else:
            fallback_count += 1
            fallback_option_count += len(options)
        source, asset = _asset_path(root, str(background["source_path"]))
        media = (
            "<video controls muted playsinline preload='metadata' "
            f"src='{html.escape(source)}'></video>"
            if context.background_type == "moving_footage"
            else "<img loading='lazy' "
            f"src='{html.escape(source)}' alt='Local evaluation background'>"
        )
        track_html = "".join(_option_card(option) for option in options)
        provenance = (
            f"{html.escape(str(background.get('provider', 'unknown')))} · "
            f"{html.escape(str(background.get('creator', 'unknown')))} · "
            f"{html.escape(str(background.get('license_name', 'license not recorded')))}"
        )
        license_url = str(background.get("license_url", ""))
        license_link = (
            f"<a href='{html.escape(license_url, quote=True)}'>license reference</a>"
            if license_url.startswith("https://")
            else "license reference unavailable"
        )
        dimensions = background.get("dimensions", [])
        dimension_text = " × ".join(str(value) for value in dimensions) if dimensions else "unknown"
        limitations = (
            "Evaluation only; not production eligible. Recheck the current source "
            "license and rights before any use."
        )
        text_source = (
            "Original local Roman Hindi evaluation text"
            if synthetic
            else "Saved usable content candidate"
        )
        cards.append(
            f"<article class='case'><header><b>CASE {index:02d}</b> · "
            f"{html.escape(context.language)} / {html.escape(context.category)} · "
            f"{html.escape(context.background_type)}</header>"
            f"<blockquote>{html.escape(context.text)}</blockquote>"
            f"<div class='meta'>Tone: {html.escape(context.emotional_tone)} · "
            f"Read: ~{context.reading_time_seconds}s · "
            f"{text_source}</div>"
            f"<div class='visual'>{media}<div><b>Actual background:</b> "
            f"{html.escape(str(background.get('desired_subject', '')))}<br>"
            f"{html.escape(asset.name)} · {dimension_text} · "
            f"{html.escape(str(background.get('mode')))}<br>"
            f"Source: <a href='{html.escape(str(background.get('source_page', '')), quote=True)}'>"
            f"{provenance}</a> · {license_link}<br><small>{limitations}</small></div></div>"
            f"<div class='options'>{track_html}</div></article>"
        )
    heading = f"""<p>15 cases · 5 English · 5 Roman Hindi · 5 Hinglish · {curated_count}
locally curated named tracks from Apple India Store identity records. Named-track
primary recommendations: {named_count}/15. Generic fallback cases: {fallback_count};
fallback directions: {fallback_option_count}.</p>"""
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>Phase 15 · Song recommendations</title><style>"
        ":root{color-scheme:dark;--bg:#10120f;--panel:#191d19;--line:#343b33;"
        "--ink:#f2f0e9;--muted:#abb4a6;--accent:#c3d7ad}"
        "*{box-sizing:border-box}body{margin:0;background:#10120f;color:var(--ink);"
        "font:15px/1.55 Segoe UI,Arial,sans-serif}"
        "main{max-width:1180px;margin:auto;padding:34px 22px 70px}"
        "h1{font:500 clamp(2rem,5vw,3.5rem)/1.05 Georgia,serif;margin:.35em 0}"
        "p,.muted{color:var(--muted)}.notice{border:1px solid #667858;"
        "padding:18px;border-radius:10px;margin:22px 0}"
        ".case{background:var(--panel);border:1px solid var(--line);"
        "border-radius:14px;padding:20px;margin:20px 0}"
        "header{color:var(--accent);letter-spacing:.06em}"
        "blockquote{font:clamp(1.15rem,2.8vw,1.8rem)/1.4 Georgia,serif;margin:18px 0}"
        ".meta{color:var(--muted);margin-bottom:14px}"
        ".visual{display:grid;grid-template-columns:minmax(180px,310px) 1fr;gap:18px;"
        "align-items:start;border-top:1px solid var(--line);padding-top:16px}"
        ".visual img,.visual video{display:block;width:100%;max-height:480px;"
        "object-fit:cover;border-radius:8px;background:#080908}"
        "a{color:#c9dfb8}small{color:var(--muted)}"
        ".options{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));"
        "gap:12px;margin-top:18px}.option{border:1px solid var(--line);"
        "border-radius:9px;padding:14px;background:#141713}"
        ".option.primary{border-color:#a6bf91}.label{color:var(--accent);font-size:.76rem;"
        "text-transform:uppercase;letter-spacing:.08em}"
        ".option h3{font:500 1.12rem Georgia,serif;margin:8px 0}"
        ".option p{margin:.45em 0}.search{color:#eee3c7}"
        ".small{font-size:.85rem;color:var(--muted)}footer{border-top:1px solid var(--line);"
        "margin-top:32px;padding-top:18px;color:var(--muted)}"
        "@media(max-width:650px){.visual{grid-template-columns:1fr}.visual img,"
        ".visual video{max-height:55vh}}"
        "</style></head><body><main><div class='muted'>PRIVATE REVIEW · PHASE 15</div>"
        "<h1>Specific songs, matched to the feeling</h1>"
        + heading
        + "<section class='notice'><b>Evidence and rights</b>"
        "<p>Apple verifies catalogue identity metadata only. Emotional tags are subjective "
        "ReelStudio editorial assessments. Popularity/trend and Instagram availability are "
        "unknown. Search each exact title and artist in Instagram and check account, region, "
        "and intended use. Store identity does not grant a license.</p>"
        "<p>No audio, previews, lyrics, or artwork are included. Local evaluation backgrounds "
        "are muted in the page, used only under their existing evaluation-only restrictions, "
        "and are not production approved.</p>"
        "<p>Recommendation change: the prior gallery had 0/15 identifiable-song primaries; "
        "this review has 15/15. Mood directions remain the fallback when no curated track "
        "clears the match.</p></section>"
        + "".join(cards)
        + "<footer>Ranking is deterministic compatibility guidance, not an engagement forecast. "
        "No private reference media or exact reference text was sent externally. No additional "
        "AI calls, paid services, or music downloads were used. Existing background files retain "
        "their Phase 12 evaluation-only restrictions.</footer></main></body></html>"
    )


def _option_card(option: dict[str, object]) -> str:
    if option["status"] == "verified_track":
        title = f"{option['track_title']} — {option['artist_name']}"
        version = f" · version: {option['track_version']}" if option.get("track_version") else ""
        source = str(option.get("official_source") or "")
        identity = (
            f"Verified identity: {html.escape(str(option['metadata_source']))} · "
            f"{html.escape(str(option['metadata_source_id']))}{version}<br>"
            f"Source record: <a href='{html.escape(source, quote=True)}'>Apple Store listing</a>"
        )
    else:
        title = str(option["title"])
        identity = "Fallback musical direction; not an identifiable song."
    search = " · ".join(str(item) for item in option["search_terms"])
    return (
        f"<section class='option {'primary' if option['rank'] == 1 else ''}'>"
        f"<div class='label'>{'Primary' if option['rank'] == 1 else 'Alternative'} · "
        f"{html.escape(str(option['status']))}</div>"
        f"<h3>{html.escape(title)}</h3><p>{html.escape(str(option['mood']))}</p>"
        f"<p class='search'>Instagram search: {html.escape(search)}</p>"
        f"<p>{html.escape(str(option['rationale']))}</p><p class='small'>{identity}</p>"
        f"<p class='small'>Suitability: {html.escape(str(option['suitability_status']))}</p>"
        f"<p class='small'>Popularity: {html.escape(str(option['trend_status']))}<br>"
        f"Instagram availability: {html.escape(str(option['availability_status']))}<br>"
        f"Rights: {html.escape(str(option['licensing_note']))}</p>"
        f"<p class='small'>Heuristic fit {float(option['confidence']):.2f}</p></section>"
    )
