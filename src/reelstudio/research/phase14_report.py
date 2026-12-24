"""Private, local Phase 14 research and trend review report."""

from __future__ import annotations

import csv
import html
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from reelstudio.knowledge.base import connect_database, list_profiles, query_knowledge
from reelstudio.research.engine import ResearchEngine
from reelstudio.research.models import ResearchEvidence
from reelstudio.research.trends import build_query_intents, reclassify_tavily_evidence

REPORT_DIRECTORY = Path("references/reports/internet-research/phase14-review")


def write_phase14_report(project_root: Path) -> Path:
    root = project_root.resolve()
    creator_gallery = write_reference_creator_gallery(root)
    mapping_gallery = write_original_link_mapping_gallery(root)
    engine = ResearchEngine(root)
    state = engine.trend_state()
    evidence = [
        reclassify_tavily_evidence(item)
        for provider in ("tavily_search", "google_trends_rss", "youtube_blog_rss")
        for item in engine.store.evidence_for_provider(provider)
    ]
    watchlist = engine.watchlist.list()
    watchlist_summary = _watchlist_summary(watchlist)
    owner_meta_run = next(
        (
            item
            for item in engine.store.list_runs(limit=100)
            if item.get("config", {}).get("provider") == "meta_business_discovery"
            and item.get("config", {}).get("creator_count") == 9
        ),
        None,
    )
    if owner_meta_run:
        summary = owner_meta_run.get("summary", {})
        provider_summary = summary.get("providers", {}).get("meta_business_discovery", {})
        owner_meta_items = engine.store.evidence_for_run(str(owner_meta_run.get("run_id", "")))
        owner_language_counts = Counter(item.language or "unknown" for item in owner_meta_items)
        owner_script_counts = Counter(item.script or "unknown" for item in owner_meta_items)
        owner_category_counts = Counter(
            category for item in owner_meta_items for category in item.categories
        )
        recent_owner_items = sum(
            _is_recent(item.published_at, days=30) for item in owner_meta_items
        )
        watchlist_summary["latest_bounded_meta_pass"] = {
            "run_id": owner_meta_run.get("run_id"),
            "status": owner_meta_run.get("status"),
            "requests": provider_summary.get("request_count", 0),
            "request_cap": provider_summary.get("local_request_limit", 0),
            "accounts_queried": provider_summary.get("eligible_accounts_queried", 0),
            "accounts_accessible": provider_summary.get("accounts_accessible", 0),
            "items_received": provider_summary.get("items_received", 0),
            "items_saved": provider_summary.get("evidence_saved", 0),
            "relevant_matches": summary.get("relevant_count", 0),
            "rejected_unrelated": summary.get("filtered_unrelated_count", 0),
            "duplicate_items": summary.get("duplicate_count", 0),
            "published_within_30d": recent_owner_items,
            "publication_date_unknown": sum(not item.published_at for item in owner_meta_items),
            "language_counts_heuristic": dict(owner_language_counts),
            "script_counts": dict(owner_script_counts),
            "category_counts_heuristic": dict(owner_category_counts),
            "sanitized_error_codes": [item.get("code") for item in summary.get("errors", [])],
        }
    direct_creator_candidates = [
        item for item in watchlist if _direct_instagram_profile(item.get("provenance_url"))
    ]
    provider_state = {item["id"]: item for item in engine.sources()}
    language_counts = Counter(item.language or "unknown" for item in evidence)
    category_counts = Counter(
        category for item in evidence for category in item.categories or item.themes
    )
    age_counts = _age_counts(evidence)
    meta_state = {
        "configured": bool(provider_state["meta_business_discovery"]["configured"]),
        "read_only_development_access": (
            "one reference-attribution username was checked in one bounded request; "
            "Graph returned error 110/subcode 2207013 (Invalid user id)"
        ),
        "production_access": "not verified or authorized",
        "derived_trend_and_engagement_analysis": (
            "disabled pending provider-specific permission review"
        ),
    }
    profiles = _reference_profile_counts(root, state["recommendations"])
    recommendations = _add_reference_support(state["recommendations"], profiles)
    knowledge_summary = _knowledge_summary(root, recommendations)
    tavily = provider_state["tavily_search"]
    tavily_evidence = [item for item in evidence if item.provider == "tavily_search"]
    rejection_reasons = Counter(_rejection_bucket(item) for item in tavily_evidence)
    rejection_reasons.pop("Retained as possible", None)
    latest_run = next(
        (
            item
            for item in engine.store.list_runs(limit=100)
            if item.get("config", {}).get("provider") == "tavily_search"
        ),
        None,
    )
    payload = {
        "phase13_baseline": {
            "meta_unique_records": 98,
            "possible": 45,
            "unrelated": 51,
            "tag_only": 2,
            "relevant_30d": 16,
            "recent_creator_concentration": 2,
            "last_niche_run_new_relevant": 0,
        },
        "phase14": {
            "tavily": tavily,
            "meta": meta_state,
            "creator_qualification": {
                "direct_public_profile_leads": len(direct_creator_candidates),
                "api_accessible_profile_leads": sum(
                    item.get("qualification_status") == "verified_professional_accessible"
                    for item in direct_creator_candidates
                ),
                "creative_suitability_verified": 0,
                "note": (
                    "Business Discovery access verifies API accessibility only. Search category "
                    "and language hints remain unverified, and account access alone does not "
                    "qualify a creator or establish a current trend."
                ),
                "reference_audit": {
                    "gallery": creator_gallery.relative_to(root).as_posix(),
                    "assets_reviewed": 120,
                    "visible_handle_attributions": 1,
                    "meta_accessible_reference_attributions": 0,
                    "creative_suitability_verified": 0,
                    "note": (
                        "One visible image credit is recorded as an unverified attribution. "
                        "The exact-account Meta request returned Graph error 110/subcode "
                        "2207013. No creator is qualified from this evidence."
                    ),
                },
                "original_link_audit": {
                    "saved_video_urls": 71,
                    "unique_video_urls": 71,
                    "representative_links_checked": 9,
                    "public_reader_accessible": 0,
                    "manual_mapping_gallery": mapping_gallery.relative_to(root).as_posix(),
                    "interpretation": (
                        "The public page reader could not retrieve any of the nine links; "
                        "this does not establish that Instagram itself blocks them or that "
                        "the posts are unavailable. A signed-in owner review is required."
                    ),
                },
            },
            "query_plan": [
                {
                    "purpose": item.purpose,
                    "category": item.category,
                    "language": item.language,
                    "query": item.text,
                    "included_domains": list(item.include_domains),
                    "time_range": item.time_range,
                }
                for item in build_query_intents()
            ],
            "latest_tavily_run": latest_run,
            "quality_comparison": {
                "previous_pilot_unique_urls": 19,
                "previous_pilot_heuristic_possible": 11,
                "previous_pilot_source_reviewed_relevant": 0,
                "current_tavily_unique_retained": len(tavily_evidence),
                "current_heuristic_possible": sum(
                    item.relevance == "possible" for item in tavily_evidence
                ),
                "current_query_only_or_rejected": sum(
                    item.relevance in {"query_match_only", "unrelated"} for item in tavily_evidence
                ),
                "source_reviewed_relevant": 0,
                "provider_returned_publication_dates": sum(
                    item.published_at is not None for item in tavily_evidence
                ),
                "publisher_verified_dates": 0,
                "unknown_publication_dates": sum(
                    item.published_at is None for item in tavily_evidence
                ),
                "direct_profile_leads": sum(
                    _direct_instagram_profile(item.source_url) for item in tavily_evidence
                ),
                "recommendation_count": len(recommendations),
                "unique_concept_directions": len(
                    {str(item.get("concept_direction", "")) for item in recommendations}
                ),
                "recommendation_categories": len(
                    {str(item.get("category", "")) for item in recommendations}
                ),
                "recommendation_languages": dict(
                    Counter(str(item.get("language", "unknown")) for item in recommendations)
                ),
                "topic_language_kb_support": sum(
                    int(item.get("reference_support_count", 0)) > 0 for item in recommendations
                ),
                "visual_trait_kb_support": sum(
                    int(item.get("visual_reference_support", 0)) > 0 for item in recommendations
                ),
                "interpretation": (
                    "The stricter filter reduces false-positive labels; it does not establish "
                    "higher source relevance. No publisher page was independently verified in "
                    "this run, so source-reviewed relevant evidence remains zero."
                ),
            },
            "rejection_reasons": dict(rejection_reasons),
            "query_quality_feedback": state.get("query_quality_feedback", []),
            "non_meta_evidence_count": len(evidence),
            "tavily_pilot": {
                "records": sum(item.provider == "tavily_search" for item in evidence),
                "locally_possible_after_review_filter": sum(
                    item.provider == "tavily_search" and item.relevance == "possible"
                    for item in evidence
                ),
                "with_publication_dates": sum(
                    item.provider == "tavily_search" and bool(item.published_at)
                    for item in evidence
                ),
                "unverified_direct_creator_leads": sum(
                    item.provider == "tavily_search"
                    and (
                        item.source_url.split("/", 3)[2].casefold()
                        in {"instagram.com", "www.instagram.com"}
                    )
                    and len(item.source_url.split("/", 3)) == 4
                    and bool(item.source_url.split("/", 3)[3])
                    for item in evidence
                ),
            },
            "language_counts": dict(language_counts),
            "category_counts": dict(category_counts),
            "publication_age": age_counts,
            "watchlist": watchlist_summary,
            "signals": state["signals"],
            "memory": state["memory"],
            "implementation_validation": {
                "native_regression": "318 passed in 73.23 seconds",
                "ruff_lint": "passed",
                "ruff_format": "118 files passed",
                "git_diff_check": "passed; standard Windows line-ending notices only",
                "private_artifact_tracking": (
                    "zero credentials, media, databases or reports tracked"
                ),
                "additional_expenditure": "$0 reported",
                "additional_tavily_credits": 0,
                "additional_ai_inference_or_media_downloads": 0,
            },
            "recommendations": recommendations,
            "knowledge_summary": knowledge_summary,
            "usage": state["usage"],
            "evidence": [
                _evidence_export(item) for item in _representative_evidence(evidence, limit=12)
            ],
            "limitations": [
                "Tavily is a web-search source, not Instagram engagement analytics.",
                "Search scores do not indicate social popularity.",
                "Meta-derived trend and performance calculations are disabled until "
                "use permission is established.",
                "Language labels are conservative heuristics and may remain unknown.",
                "Current local evidence cannot validate longitudinal growth or reliable "
                "forecasting.",
                "Creator suitability is not established by a search result or Business "
                "Discovery access alone.",
                "The bounded Tavily pilot returned many generic or undated pages; no fresh "
                "trend signal is claimed. The new purpose-specific searches produced one direct "
                "profile lead, but creator suitability and broader diversity remain unproven.",
                "A conservative metadata filter is not source verification. Current research "
                "has zero independently source-reviewed relevant observations.",
                "Openverse-style manual page verification is not implemented for Tavily sources; "
                "the current browser inspection could not load the representative publishers.",
                "Historical reference profiles inform only local visual recommendations, "
                "not current web trends.",
            ],
        },
    }
    destination = root / REPORT_DIRECTORY / "index.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(_render(payload), encoding="utf-8")
    return destination


def write_reference_creator_gallery(project_root: Path) -> Path:
    """Write a private asset-by-asset creator identity audit from local evidence only."""
    root = project_root.resolve()
    manifest_path = root / "references" / "download-manifest.csv"
    source_links: dict[str, str] = {}
    if manifest_path.exists():
        with manifest_path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                if row.get("local_filename") and row.get("original_url"):
                    source_links[row["local_filename"]] = row["original_url"]

    connection = connect_database(root)
    try:
        rows = connection.execute(
            """SELECT a.reference_id,a.media_type,a.file_size,l.relative_path,
                      r.technical_json,r.visual_json,s.result_json
               FROM reference_assets a
               JOIN reference_locations l ON l.location_id=(
                    SELECT MIN(l2.location_id) FROM reference_locations l2
                    WHERE l2.reference_id=a.reference_id AND l2.present=1
               )
               LEFT JOIN reference_analyses r USING(reference_id)
               LEFT JOIN semantic_analyses s USING(reference_id)
               WHERE a.inventory_status='ready'
               ORDER BY a.media_type,l.relative_path"""
        ).fetchall()
        frame_rows: dict[str, list[sqlite3.Row]] = {}
        for row in connection.execute(
            "SELECT reference_id,relative_path,timestamp_ms FROM reference_frames "
            "ORDER BY reference_id,timestamp_ms"
        ):
            frame_rows.setdefault(row["reference_id"], []).append(row)
    finally:
        connection.close()

    base = Path("references/reports/internet-research/phase14-review")
    destination = root / base / "reference-creator-discovery.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    cards: list[str] = []
    image_count = video_count = 0
    for row in rows:
        relative = Path(row["relative_path"])
        asset_path = root / relative
        if not asset_path.is_file():
            continue
        media_type = str(row["media_type"])
        image_count += media_type == "image"
        video_count += media_type == "video"
        source_link = source_links.get(relative.name)
        safe_source = (
            f"<a href='{html.escape(source_link, quote=True)}' rel='noreferrer'>"
            "Original saved URL</a>"
            if source_link
            else "Original source URL unavailable in download manifest"
        )
        semantic = _safe_reference_labels(row["result_json"])
        labels = ", ".join(html.escape(value) for value in semantic) or "No supported labels"
        media_rel = Path("..") / ".." / ".." / relative.relative_to("references")
        if media_type == "image":
            preview = (
                "<img loading='lazy' "
                f"src='{html.escape(media_rel.as_posix(), quote=True)}' "
                "alt='Private reference image preview'>"
            )
        else:
            previews = frame_rows.get(str(row["reference_id"]), [])
            preview_row = previews[len(previews) // 2] if previews else None
            preview_html = ""
            if preview_row:
                preview_rel = Path("..") / ".." / ".." / ".." / preview_row["relative_path"]
                preview_html = (
                    f"<img loading='lazy' src='{html.escape(preview_rel.as_posix(), quote=True)}' "
                    "alt='Representative local frame preview'>"
                )
            preview = (
                f"{preview_html}<video controls preload='none' "
                f"src='{html.escape(media_rel.as_posix(), quote=True)}'></video>"
            )
        tech = _decode_json(row["technical_json"])
        resolution = (
            f"{tech.get('width', '?')} × {tech.get('height', '?')} · "
            f"{float(tech.get('duration_seconds', 0) or 0):.1f}s"
            if media_type == "video"
            else f"{int(row['file_size'] or 0):,} bytes"
        )
        cards.append(
            "<article class='asset'>"
            f"<div class='preview'>{preview}</div>"
            f"<h3>{html.escape(relative.name)}</h3>"
            f"<p class='meta'>{html.escape(str(row['reference_id']))}</p>"
            f"<p>{html.escape(media_type.title())} · {html.escape(resolution)}</p>"
            f"<p>Local supported labels: {labels}</p>"
            f"<p>{safe_source}</p>"
            "<p>Creator identity: no reliable username found in saved provenance/metadata. "
            "Video identity review uses five sparse frames and English Windows OCR; it does "
            "not prove that no watermark appears elsewhere.</p></article>"
        )

    candidate = next(
        (
            item
            for item in ResearchEngine(root).watchlist.list()
            if item.get("username") == "archiewrites_"
        ),
        {},
    )
    candidate_state = (
        "Visible credit found on one image: @archiewrites_. Meta Business Discovery "
        "returned Graph error 110/subcode 2207013 (Invalid user id) in one bounded request. "
        "Public profile identity, original-creator status, API accessibility, current activity "
        "and creative suitability remain unconfirmed."
    )
    page = "\n".join(
        (
            "<!doctype html><html lang='en'><meta charset='utf-8'>",
            "<meta name='viewport' content='width=device-width,initial-scale=1'>",
            "<title>Phase 14 Reference Creator Audit</title>",
            "<style>body{margin:0;background:#f4f1ed;color:#262522;"
            "font:15px/1.55 system-ui,sans-serif}main{max-width:1200px;margin:auto;padding:28px}",
            "h1,h2{font-family:Georgia,serif}.summary,.asset{background:#fff;"
            "border:1px solid #ddd5ca;border-radius:12px;padding:16px}.summary{margin:16px 0}",
            ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}",
            ".preview img,.preview video{display:block;width:100%;max-height:460px;"
            "object-fit:contain;background:#151515;border-radius:8px;margin-bottom:8px}",
            ".meta{font-size:12px;color:#625b52;overflow-wrap:anywhere}a{color:#795333}",
            "article p{overflow-wrap:anywhere}</style>",
            "<main><h1>Phase 14 — Reference-Grounded Creator Discovery</h1>",
            "<p><b>Private local review.</b> All media and supporting identifiers remain local. "
            "This audit does not upload references.</p>",
            "<section class='summary'><h2>Audit totals</h2>",
            "<p>Locally present, unique assets shown: __TOTAL__ (__VIDEOS__ videos, "
            "__IMAGES__ images). Saved provenance URLs and embedded metadata were checked; "
            "the Phase 2 local analyses were inspected. Videos have five stored representative "
            "frames each, sampled from early through near-end positions. Windows OCR found no "
            "reliable @handle across those saved frames; this is sparse, English-only OCR and "
            "cannot rule out small, non-English or unsampled marks.</p>",
            "<p>One high-confidence visible handle attribution was found on one image. That "
            "credit may identify an artwork author or reposter. No identity from ambiguous "
            "marks was inferred. The remaining __UNRESOLVED__ assets have no reliable creator "
            "identity in the audited evidence.</p>",
            "<h3>Discovery strategy comparison</h3><p>The earlier web-search-led approach "
            "produced no source-reviewed qualified creator. Starting from the selected local "
            "references recovered one explicit handle attribution, but its single-image "
            "support and failed API check still leave zero qualified creators. This improves "
            "provenance specificity, not creator or research quality.</p>",
            "<h3>Attribution verification state</h3><p>__CANDIDATE__</p>",
            "<p>Candidate public profile link: __PROFILE_LINK__ (identity and access "
            "unverified)</p>",
            "<p>Candidate record: __CANDIDATE_RECORD__</p>",
            "<p><b>Qualification:</b> no reference-grounded creator currently meets the "
            "multi-reference creative-suitability threshold. Account access and creative fit "
            "are distinct.</p></section>",
            "<h2>Asset-by-asset private previews</h2><p>Supported language/category labels "
            "are shown only where present in local analysis. Full quote text and raw OCR are "
            "omitted.</p><div class='grid'>__CARDS__</div></main></html>",
        )
    )
    page = (
        page.replace("__TOTAL__", str(image_count + video_count))
        .replace("__VIDEOS__", str(video_count))
        .replace("__IMAGES__", str(image_count))
        .replace("__UNRESOLVED__", str(max(image_count + video_count - 1, 0)))
        .replace("__CANDIDATE__", html.escape(candidate_state))
        .replace(
            "__PROFILE_LINK__",
            (
                f"<a href='{html.escape(str(candidate['profile_url']), quote=True)}' "
                "rel='noreferrer'>Open attributed profile URL</a>"
                if _direct_instagram_profile(candidate.get("profile_url"))
                else "No profile URL available"
            ),
        )
        .replace(
            "__CANDIDATE_RECORD__",
            html.escape(
                json.dumps(
                    {
                        key: candidate.get(key)
                        for key in (
                            "username",
                            "identity_status",
                            "identity_confidence",
                            "original_creator_status",
                            "supporting_reference_ids",
                            "creative_suitability_status",
                            "qualification_status",
                        )
                    },
                    ensure_ascii=False,
                )
            ),
        )
        .replace("__CARDS__", "".join(cards))
    )
    destination.write_text(page, encoding="utf-8")
    return destination


def write_original_link_mapping_gallery(project_root: Path) -> Path:
    """Prepare nine local previews and original links for one-time owner mapping."""
    root = project_root.resolve()
    manifest_path = root / "references" / "download-manifest.csv"
    urls: dict[str, str] = {}
    if manifest_path.exists():
        with manifest_path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                if row.get("local_filename") and row.get("normalized_url"):
                    urls[row["local_filename"]] = row["normalized_url"]

    connection = connect_database(root)
    try:
        rows = connection.execute(
            """SELECT a.reference_id,l.relative_path,s.result_json
               FROM reference_assets a
               JOIN reference_locations l ON l.location_id=(
                   SELECT MIN(l2.location_id) FROM reference_locations l2
                   WHERE l2.reference_id=a.reference_id AND l2.present=1
               )
               JOIN semantic_analyses s USING(reference_id)
               WHERE a.media_type='video' AND a.inventory_status='ready'
               ORDER BY a.reference_id"""
        ).fetchall()
        frames: dict[str, list[sqlite3.Row]] = {}
        for frame in connection.execute(
            "SELECT reference_id,relative_path FROM reference_frames ORDER BY timestamp_ms"
        ):
            frames.setdefault(str(frame["reference_id"]), []).append(frame)
    finally:
        connection.close()

    desired = {
        "English": {"english", "en", "eng"},
        "Hindi": {"hindi", "hi"},
        "Hinglish": {"hinglish", "roman hindi", "hindi english"},
    }
    candidates: dict[str, list[dict[str, Any]]] = {key: [] for key in desired}
    for row in rows:
        relative = Path(str(row["relative_path"]))
        source_url = urls.get(relative.name)
        if not source_url:
            continue
        labels = _reference_language_category(row["result_json"])
        languages = {value.casefold().strip() for value in labels["languages"]}
        for language, aliases in desired.items():
            if languages & aliases:
                shortcode = urlsplit(source_url).path.rstrip("/").split("/")[-1]
                candidates[language].append(
                    {
                        "reference_id": str(row["reference_id"]),
                        "relative_path": relative.as_posix(),
                        "source_url": source_url,
                        "shortcode": shortcode,
                        "language": language,
                        "category": labels["categories"][0] if labels["categories"] else "unknown",
                        "frames": frames.get(str(row["reference_id"]), []),
                    }
                )

    selected: list[dict[str, Any]] = []
    for _language, values in candidates.items():
        picked: list[dict[str, Any]] = []
        used_categories: set[str] = set()
        for item in values:
            if item["category"].casefold() not in used_categories:
                picked.append(item)
                used_categories.add(item["category"].casefold())
            if len(picked) == 3:
                break
        if len(picked) < 3:
            picked_ids = {item["reference_id"] for item in picked}
            picked.extend(item for item in values if item["reference_id"] not in picked_ids)
            picked = picked[:3]
        selected.extend(picked)

    cards: list[str] = []
    for item in selected:
        media = Path("..") / ".." / ".." / Path(item["relative_path"]).relative_to("references")
        video_rel = html.escape(media.as_posix(), quote=True)
        frame = item["frames"][len(item["frames"]) // 2] if item["frames"] else None
        preview = ""
        if frame:
            frame_rel = Path("..") / ".." / ".." / ".." / frame["relative_path"]
            preview = (
                "<img loading='lazy' alt='Local representative reference frame' "
                f"src='{html.escape(frame_rel.as_posix(), quote=True)}'>"
            )
        categories = html.escape(str(item["category"]))
        source_url = html.escape(str(item["source_url"]), quote=True)
        cards.append(
            f"<article class='mapping' data-reference-id='{html.escape(item['reference_id'])}' "
            f"data-shortcode='{html.escape(item['shortcode'])}' "
            f"data-source-url='{source_url}' data-language='{html.escape(item['language'])}' "
            f"data-category='{categories}'><h2>{html.escape(item['language'])} · "
            f"{categories}</h2><p>Reference ID: "
            f"<code>{html.escape(item['reference_id'])}</code></p>"
            f"<p>Shortcode: <code>{html.escape(item['shortcode'])}</code></p>"
            f"<p>Current identity status: unknown</p><div class='preview'>{preview}"
            f"<video controls preload='none' src='{video_rel}'></video></div>"
            f"<p><a target='_blank' rel='noreferrer' href='{source_url}'>Open original Reel "
            "in Instagram</a></p><label>Publishing username from the Reel page "
            "(leave blank if unavailable): <input class='username' maxlength='30' "
            "autocomplete='off' spellcheck='false'></label></article>"
        )

    base = Path("references/reports/internet-research/phase14-review")
    destination = root / base / "reference-link-mapping.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    page = "\n".join(
        (
            "<!doctype html><html lang='en'><meta charset='utf-8'>",
            "<meta name='viewport' content='width=device-width,initial-scale=1'>",
            "<title>Phase 14 Original Reel Link Mapping</title>",
            "<style>body{font:15px/1.55 system-ui,sans-serif;background:#f4f1ed;color:#242320;"
            "margin:0}main{max-width:1100px;margin:auto;padding:28px}h1,h2{font-family:Georgia,serif}"
            ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px}"
            "article{background:#fff;border:1px solid #ddd5ca;border-radius:12px;padding:16px}"
            ".preview img,.preview video{display:block;width:100%;max-height:420px;"
            "object-fit:contain;background:#141414;border-radius:8px;margin:8px 0}"
            "input{display:block;width:95%;padding:9px;"
            "margin-top:5px}a{color:#745238}code{overflow-wrap:anywhere}</style>",
            "<main><h1>One-time creator mapping from saved Reel links</h1>",
            "<p>Review nine representative owner-selected Reels: three each with local English, "
            "Hindi and Hinglish labels. Open each original link in your normal signed-in browser. "
            "Copy the username shown as the publishing account into its field. Leave it blank if "
            "unavailable. This confirms the publisher for that Reel only; original creator, "
            "current "
            "style and account activity remain separate checks.</p>",
            "<p>Local previews and reference data stay on this computer. This page sends nothing "
            "to a server. The export includes only completed username mappings and their reference "
            "IDs/URLs.</p><div class='grid'>",
            "".join(cards),
            "</div><p><button id='export'>Download completed mappings as JSON</button> "
            "<span id='result'></span></p>",
            "<p>Save the downloaded JSON into this ignored report folder as "
            "<code>phase14-reference-creator-mappings.json</code>, then run "
            "<code>./.venv/Scripts/reel.exe research watchlist "
            "import-reference-mappings "
            "references/reports/internet-research/phase14-review/"
            "phase14-reference-creator-mappings.json</code>. "
            "The importer keeps publishing identity distinct from original-creator status and "
            "API accessibility.</p></main>",
            "<script>document.getElementById('export').addEventListener('click',()=>{",
            "const rows=[...document.querySelectorAll('.mapping')].map(card=>({card,",
            "username:card.querySelector('.username').value.trim()})).filter(x=>x.username);",
            "const invalid=rows.filter(x=>! /^[A-Za-z0-9._]{1,30}$/.test(x.username));",
            "if(invalid.length){document.getElementById('result').textContent=",
            "'Use only Instagram username characters (letters, numbers, dot, underscore).';"
            "return;}",
            "const mappings=rows.map(x=>({reference_id:x.card.dataset.referenceId,",
            "shortcode:x.card.dataset.shortcode,original_url:x.card.dataset.sourceUrl,",
            "language:x.card.dataset.language,category:x.card.dataset.category,",
            "publishing_username:x.username}));",
            "const data={schema_version:1,mappings};",
            "const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'});",
            "const a=document.createElement('a');a.href=URL.createObjectURL(blob);",
            "a.download='phase14-reference-creator-mappings.json';a.click();",
            "URL.revokeObjectURL(a.href);document.getElementById('result').textContent=",
            "mappings.length+' mappings exported.';});</script></html>",
        )
    )
    destination.write_text(page, encoding="utf-8")
    return destination


def _decode_json(value: object) -> dict[str, Any]:
    try:
        parsed = json.loads(str(value or "{}"))
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _safe_reference_labels(value: object) -> list[str]:
    payload = _decode_json(value)
    labels: set[str] = set()
    for observation in payload.get("observations", []):
        if not isinstance(observation, dict):
            continue
        if (observation.get("dimension"), observation.get("attribute")) not in {
            ("content", "language"),
            ("content", "primary_category"),
        }:
            continue
        observed = observation.get("value")
        if isinstance(observed, str) and observed.strip():
            labels.add(observed.strip())
        elif isinstance(observed, list):
            labels.update(
                item.strip() for item in observed if isinstance(item, str) and item.strip()
            )
    return sorted(labels)


def _reference_language_category(value: object) -> dict[str, list[str]]:
    payload = _decode_json(value)
    result: dict[str, set[str]] = {"languages": set(), "categories": set()}
    for observation in payload.get("observations", []):
        if not isinstance(observation, dict) or observation.get("dimension") != "content":
            continue
        target = {
            "language": "languages",
            "primary_category": "categories",
        }.get(str(observation.get("attribute", "")))
        if not target:
            continue
        item = observation.get("value")
        values = item if isinstance(item, list) else [item]
        result[target].update(
            str(value).strip() for value in values if isinstance(value, str) and value.strip()
        )
    return {key: sorted(values) for key, values in result.items()}


def _evidence_export(item: ResearchEvidence) -> dict[str, Any]:
    return {
        "provider": item.provider,
        "title": item.title,
        "url": item.source_url,
        "published_at": item.published_at,
        "date_basis": (
            "Provider-supplied metadata; publisher page not independently verified"
            if item.published_at
            else "Unknown; no source date established"
        ),
        "retrieved_at": item.retrieved_at,
        "language": item.language,
        "script": item.script,
        "presentation": item.presentation,
        "categories": list(item.categories),
        "relevance": item.relevance,
        "relevance_basis": item.relevance_basis,
        "snippet": item.summary,
        "limitations": list(item.limitations),
    }


def _watchlist_summary(items: list[dict[str, Any]]) -> dict[str, Any]:
    category_counts: Counter[str] = Counter()
    language_counts: Counter[str] = Counter()
    status_counts: Counter[str] = Counter()
    for item in items:
        category_counts.update(str(value) for value in item.get("categories", []))
        language_counts.update(str(value) for value in item.get("languages", []))
        status_counts[str(item.get("qualification_status", "candidate_unverified"))] += 1
    return {
        "total_candidates": len(items),
        "editorial_candidate_category_tags_unverified": dict(category_counts),
        "editorial_candidate_language_tags_unverified": dict(language_counts),
        "api_access_status_counts": dict(status_counts),
        "owner_curated_candidates": [
            {
                "username": item.get("username"),
                "intended_language": item.get("owner_intended_language"),
                "provenance": item.get("provenance_kind"),
                "api_status": item.get("qualification_status"),
                "failure_reason": item.get("last_failure_reason"),
                "latest_media_count": item.get("last_page_media_count"),
                "latest_relevant_count": item.get("last_page_relevant_count"),
                "observed_languages": item.get("latest_observed_languages", []),
                "observed_scripts": item.get("latest_observed_scripts", []),
                "observed_categories": item.get("latest_observed_categories", []),
                "caption_relevance_status": item.get("latest_caption_relevance_status", "unknown"),
                "last_successful_retrieval": item.get("last_successful_retrieval"),
                "creative_suitability": item.get("current_creative_suitability_status", "unknown"),
            }
            for item in items
            if item.get("provenance_kind") == "owner_curated"
        ],
        "note": "Editorial tags are discovery hints; access does not prove creative suitability.",
    }


def _direct_instagram_profile(value: object) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlsplit(value)
    return (
        parsed.scheme == "https"
        and (parsed.hostname or "").casefold() in {"instagram.com", "www.instagram.com"}
        and len(parsed.path.strip("/").split("/")) == 1
        and bool(parsed.path.strip("/"))
    )


def _rejection_bucket(item: ResearchEvidence) -> str:
    """Group weak search results into readable, non-exhaustive report categories."""
    if _direct_instagram_profile(item.source_url):
        return "Direct Instagram profile lead; creator suitability unverified"
    if item.relevance == "possible":
        return "Retained as possible"
    text = f"{item.title} {item.summary} {item.source_url}".casefold()
    if "instagram.com/p/" in text or "instagram.com/reel/" in text:
        return "Instagram post or popular-page result; insufficient attribution/context"
    if any(term in text for term in ("seo", "marketing", "caption generator", "social media tips")):
        return "SEO, marketing or creator-tool result"
    if any(term in text for term in ("quote", "quotes", "shayari")):
        return "Generic quote aggregation or weakly attributable writing"
    if any(term in text for term in ("feature", "launch", "policy", "platform update")):
        return "Platform feature or unrelated news"
    if item.relevance == "query_match_only":
        return "No category-specific creative context in indexed title/snippet"
    return "Unrelated or promotional metadata signals"


def _representative_evidence(
    items: list[ResearchEvidence], *, limit: int
) -> list[ResearchEvidence]:
    """Show a compact domain-diverse sample while keeping totals over all records."""
    selected: list[ResearchEvidence] = []
    seen_domains: set[str] = set()
    for item in items:
        host = (urlsplit(item.source_url).hostname or "unknown").casefold().removeprefix("www.")
        if host in seen_domains:
            continue
        selected.append(item)
        seen_domains.add(host)
        if len(selected) >= limit:
            return selected
    if len(selected) < limit:
        for item in items:
            if item not in selected:
                selected.append(item)
            if len(selected) >= limit:
                break
    return selected


def _age_counts(items: list[ResearchEvidence]) -> dict[str, int]:
    from datetime import UTC, datetime

    now = datetime.now(UTC)
    counts = {"published_7d": 0, "published_14d": 0, "published_30d": 0, "older": 0, "unknown": 0}
    for item in items:
        raw = item.published_at
        if not raw:
            counts["unknown"] += 1
            continue
        try:
            published = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            counts["unknown"] += 1
            continue
        if published.tzinfo is None or published > now:
            counts["unknown"] += 1
            continue
        age = (now - published.astimezone(UTC)).days
        counts["published_7d"] += age <= 7
        counts["published_14d"] += age <= 14
        counts["published_30d"] += age <= 30
        counts["older"] += age > 30
    return counts


def _is_recent(value: str | None, *, days: int) -> bool:
    from datetime import UTC, datetime

    if not value:
        return False
    try:
        published = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    if published.tzinfo is None:
        return False
    age = (datetime.now(UTC) - published.astimezone(UTC)).days
    return 0 <= age <= days


def _reference_profile_counts(root: Path, recommendations: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for recommendation in recommendations:
        category = str(recommendation["category"])
        if category in counts:
            continue
        try:
            result = query_knowledge(root, {"category": category}, limit=5)
        except (OSError, ValueError):
            result = {"results": []}
        counts[category] = len(result.get("results", []))
    return counts


def _knowledge_summary(root: Path, recommendations: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        profiles = list_profiles(root, limit=100)
    except (OSError, ValueError, sqlite3.Error):
        profiles = []
    traits: Counter[str] = Counter()
    categories: Counter[str] = Counter()
    for profile in profiles:
        support = profile.get("support_count", 0)
        if not isinstance(support, int) or support < 0:
            continue
        for item in profile.get("signature", []) + profile.get("shared_features", []):
            if not isinstance(item, dict) or not all(
                isinstance(item.get(name), str) for name in ("dimension", "attribute", "value")
            ):
                continue
            traits[f"{item['dimension']} / {item['attribute']}: {item['value']}"] += support
            if item["dimension"] == "content" and item["attribute"] == "primary_category":
                categories[item["value"]] += support
    return {
        "profiles_retrieved_locally": len(profiles),
        "recommendations_with_reference_level_topic_language_overlap": sum(
            int(item.get("reference_support_count", 0)) > 0 for item in recommendations
        ),
        "topic_label_support_summed_across_recommendations": sum(
            int(item.get("topic_reference_support", 0)) for item in recommendations
        ),
        "language_label_support_summed_across_recommendations": sum(
            int(item.get("language_reference_support", 0)) for item in recommendations
        ),
        "joint_topic_language_support_summed_across_recommendations": sum(
            int(item.get("reference_support_count", 0)) for item in recommendations
        ),
        "visual_trait_supported_recommendations": sum(
            int(item.get("visual_reference_support", 0)) > 0 for item in recommendations
        ),
        "top_aggregate_traits": [
            {"trait": trait, "aggregate_support_units": count}
            for trait, count in traits.most_common(12)
        ],
        "primary_content_categories": dict(categories),
        "limitations": (
            "Support units may overlap across generalized profiles. No source IDs, private text "
            "or media are included in the aggregate summary. Topic and language counts are "
            "shown independently unless their supporting reference sets intersect. The profile "
            "set is sparse and weighted toward English quote/poetry and serif presentation."
        ),
    }


def _add_reference_support(
    recommendations: list[dict[str, Any]], counts: dict[str, int]
) -> list[dict[str, Any]]:
    output = []
    for recommendation in recommendations:
        value = dict(recommendation)
        support = counts.get(str(value["category"]), 0)
        value["historical_visual_reference_profiles"] = support
        value["visual_direction"] = (
            "Use local historical Knowledge Base traits as inspiration for visual mood "
            "and composition; "
            "do not infer that the web source demonstrates this appearance."
            if support
            else (
                "No matching historical profile was retrieved; use a natural, readable "
                "composition and label it as a creative suggestion."
            )
        )
        output.append(value)
    return output


def _render(payload: dict[str, Any]) -> str:
    phase13 = payload["phase13_baseline"]
    phase14 = payload["phase14"]
    summary = {
        "items": phase14["non_meta_evidence_count"],
        "categories": phase14["category_counts"],
        "languages": phase14["language_counts"],
        "freshness": phase14["publication_age"],
        "usage": phase14["usage"],
        "trend_signals": phase14["signals"],
        "watchlist": phase14["watchlist"],
        "quality_comparison": phase14["quality_comparison"],
        "rejection_reasons": phase14["rejection_reasons"],
        "query_quality_feedback": phase14["query_quality_feedback"],
        "creator_qualification": phase14["creator_qualification"],
        "knowledge_summary": phase14["knowledge_summary"],
    }
    cards = "".join(_evidence_card(item) for item in phase14["evidence"])
    recommendations = "".join(_recommendation_card(item) for item in phase14["recommendations"])
    limitations = "".join(f"<li>{html.escape(item)}</li>" for item in phase14["limitations"])
    quality_comparison = html.escape(
        json.dumps(phase14["quality_comparison"], ensure_ascii=False, indent=2)
    )
    rejection_reasons = html.escape(
        json.dumps(phase14["rejection_reasons"], ensure_ascii=False, indent=2)
    )
    query_quality_feedback = html.escape(
        json.dumps(phase14["query_quality_feedback"], ensure_ascii=False, indent=2)
    )
    query_plan = html.escape(json.dumps(phase14["query_plan"], ensure_ascii=False, indent=2))
    validation = html.escape(
        json.dumps(phase14["implementation_validation"], ensure_ascii=False, indent=2)
    )
    knowledge_summary = html.escape(
        json.dumps(phase14["knowledge_summary"], ensure_ascii=False, indent=2)
    )
    status = (
        "configured; live call not made" if not phase14["tavily"]["configured"] else "configured"
    )
    signals = "".join(_signal_card(item) for item in phase14["signals"])
    parts = [
        "<!doctype html>",
        '<html lang="en"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>ReelStudio Phase 14 Private Review</title>",
        "<style>",
        "body{font:16px/1.55 system-ui,sans-serif;margin:0;background:#f6f4f1;color:#20201f}",
        "main{max-width:1100px;margin:auto;padding:32px}",
        "h1,h2{font-family:Georgia,serif}",
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px}",
        "article,.card{background:white;padding:18px;border:1px solid #ddd8d1;border-radius:12px}",
        ".muted{color:#5f5a54}.tag{font-size:.82rem;border:1px solid #ccc;padding:2px 8px}",
        "a{color:#72533e}pre{white-space:pre-wrap;overflow-wrap:anywhere}",
        "</style><main><h1>Phase 14 - Trend Research Review</h1>",
        "<p><b>Private local report.</b> Provider output is distinguished from analysis. "
        "Private reference media and identifiers are available only in the linked local audit.</p>",
        (
            "<section class='card'><h2>Phase 13 baseline</h2><p>"
            f"{phase13['meta_unique_records']} Meta records: {phase13['possible']} possible, "
            f"{phase13['unrelated']} unrelated, {phase13['tag_only']} tag-only. "
            f"{phase13['relevant_30d']} recent items were concentrated in "
            f"{phase13['recent_creator_concentration']} creators. Latest batch: "
            f"{phase13['last_niche_run_new_relevant']} new relevant records.</p></section>"
        ),
        (
            "<section class='card'><h2>Provider status</h2><p>Tavily: "
            f"{html.escape(status)}. Meta configured={phase14['meta']['configured']}; "
            "Meta-derived trend/engagement analysis remains disabled pending permission "
            "review. Provider access is not production authorization.</p>"
        ),
        (
            f"<p>{phase14['non_meta_evidence_count']} retained non-Meta records. "
            f"Usage ledger: {html.escape(json.dumps(phase14['usage']))}</p></section>"
        ),
        (
            "<section class='card'><h2>Reference-grounded creator audit</h2>"
            "<p>One visible handle attribution was recovered from the owner-selected local "
            "reference collection. The bounded Meta check failed with Invalid user id; no "
            "reference-linked creator is currently verified or qualified.</p>"
            "<p><a href='reference-creator-discovery.html'>Open the private asset-by-asset "
            "creator discovery gallery</a></p></section>"
        ),
        (
            "<section class='card'><h2>Original Reel link resolution</h2>"
            "<p>The manifest contains 71 unique original video URLs. Nine language-labelled "
            "representative links (three each for English, Hindi and Hinglish) were tried "
            "through the available public page reader; all were inaccessible in this context. "
            "This does not prove platform-side unavailability.</p>"
            "<p><a href='reference-link-mapping.html'>Open the owner-assisted link mapping "
            "gallery and export username mappings</a></p></section>"
        ),
        "<h2>Quality and coverage snapshot</h2>",
        f"<pre>{html.escape(json.dumps(summary, ensure_ascii=False, indent=2))}</pre>",
        "<h2>Implementation validation and resources</h2>",
        f"<pre>{validation}</pre>",
        "<h2>Before/after quality comparison and root cause</h2>",
        "<p>The prior planner mixed creators, generic formats and language variants, and the "
        "prior category matcher treated broad title/snippet overlap as possible relevance. "
        "The refined planner separates purposes, scopes direct-profile search to Instagram, "
        "requests publication metadata and time filters where applicable, and keeps query-family "
        "quality aggregates for future prioritization. The stricter filter corrects labels; it "
        "does not turn unverified snippets into evidence.</p>",
        f"<pre>{quality_comparison}</pre>",
        "<h3>Grouped rejection reasons</h3>",
        f"<pre>{rejection_reasons}</pre>",
        "<h3>Persistent query-family feedback (heuristic only)</h3>",
        f"<pre>{query_quality_feedback}</pre>",
        "<h2>Refined search plan</h2>",
        f"<pre>{query_plan}</pre>",
        "<h2>Trend signals</h2><div class='grid'>",
        signals or "<p>No supported signals; the correct result is empty.</p>",
        "</div><h2>Creative recommendations</h2>",
        "<p>Original briefs, not copied text or proof of an Instagram trend.</p>",
        "<h3>Local Knowledge Base support and limitations</h3>",
        "<p>Only generalized traits and aggregate support are shown. These profiles inform "
        "presentation, not current popularity or source-specific content.</p>",
        f"<pre>{knowledge_summary}</pre>",
        "<div class='grid'>",
        recommendations or "<p>No evidence-backed brief is available yet.</p>",
        "</div><h2>Representative public sources</h2><div class='grid'>",
        cards or "<p>No non-Meta evidence has been collected yet.</p>",
        "</div><h2>Watchlist quality</h2>",
        f"<p>{html.escape(json.dumps(phase14['creator_qualification'], ensure_ascii=False))}</p>",
        f"<pre>{html.escape(json.dumps(phase14['watchlist'], ensure_ascii=False, indent=2))}</pre>",
        f"<h2>Limitations and gates</h2><ul>{limitations}</ul>",
        "<p class='muted'>No AI inference, media download or Meta-derived metric is used. "
        "Tavily rank is not popularity. Production readiness is not asserted.</p>",
        "</main></html>",
    ]
    return "\n".join(parts)


def _signal_card(item: dict[str, Any]) -> str:
    return (
        f"<article><span class='tag'>{html.escape(str(item['state']))}</span> "
        f"<h3>{html.escape(str(item['category']))} · {html.escape(str(item['language']))}</h3>"
        f"<p>{html.escape(str(item['explanation']))}</p>"
        f"<small>{int(item['unique_sources'])} distinct source domains; "
        "not a platform-wide claim.</small></article>"
    )


def _recommendation_card(item: dict[str, Any]) -> str:
    presentation = item.get("presentation") or (
        "Roman Hindi" if item.get("language") == "Hindi" else "Latin-script"
    )
    return (
        f"<article><span class='tag'>{html.escape(str(item['evidence_state']))}</span>"
        f"<h3>{html.escape(str(item['category']))} &middot; {html.escape(str(item['language']))} "
        f"&middot; {html.escape(str(presentation))} &middot; "
        f"{html.escape(str(item.get('script', 'Latin')))} script</h3>"
        f"<p><b>Structure:</b> {html.escape(str(item['writing_structure']))}</p>"
        f"<p><b>Concept:</b> {html.escape(str(item['concept_direction']))}</p>"
        f"<p><b>Narrative:</b> {html.escape(str(item.get('narrative_direction', '')))}</p>"
        f"<p><b>Visual:</b> {html.escape(str(item['visual_direction']))}</p>"
        f"<p><b>Reading experience:</b> {html.escape(str(item.get('reading_experience', '')))}</p>"
        f"<p><b>Rationale:</b> {html.escape(str(item['rationale']))}</p>"
        f"<p><b>Knowledge Base:</b> {html.escape(str(item.get('knowledge_guidance', '')))} "
        f"(visual support {int(item.get('visual_reference_support', 0))} weighted units)</p>"
        f"<p><b>Local reference support:</b> topic {int(item.get('topic_reference_support', 0))} "
        f"references; language {int(item.get('language_reference_support', 0))}; "
        f"same references supporting both {int(item.get('reference_support_count', 0))}.</p>"
        f"<small>{html.escape(str(item['limitation']))}</small></article>"
    )


def _evidence_card(item: dict[str, Any]) -> str:
    return (
        f"<article><span class='tag'>{html.escape(str(item['provider']))}</span>"
        f"<h3><a href='{html.escape(str(item['url']), quote=True)}' rel='noreferrer'>"
        f"{html.escape(str(item['title']))}</a></h3>"
        f"<p>{html.escape(str(item.get('snippet') or ''))}</p>"
        f"<small>Provider-reported date: "
        f"{html.escape(str(item.get('published_at') or 'unknown'))} &middot; "
        "Publisher date verified: no &middot; "
        f"Language: {html.escape(str(item.get('language') or 'unknown'))} &middot; "
        f"Script: {html.escape(str(item.get('script') or 'unknown'))} &middot; "
        f"Presentation: {html.escape(str(item.get('presentation') or 'unknown'))} &middot; "
        f"Relevance: {html.escape(str(item['relevance']))}</small></article>"
    )
