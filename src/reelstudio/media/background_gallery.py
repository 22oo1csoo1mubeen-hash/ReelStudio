"""Private local review gallery for discovered background candidates."""

from __future__ import annotations

import html
import json
from pathlib import Path
from urllib.parse import quote

from reelstudio.media.background_models import BackgroundCandidate


def write_background_gallery(
    project_root: Path,
    candidates: list[BackgroundCandidate],
    *,
    output: Path | None = None,
    rejected: list[dict[str, object]] | None = None,
    provider_events: list[dict[str, object]] | None = None,
) -> Path:
    root = project_root.resolve()
    target = output or root / "references" / "reports" / "background-discovery" / "phase11-review"
    target = target.resolve()
    private_root = (root / "references" / "reports").resolve()
    if not target.is_relative_to(private_root):
        raise ValueError("Background review galleries must be written below references/reports/.")
    target.mkdir(parents=True, exist_ok=True)
    cards = "\n".join(_card(root, candidate) for candidate in candidates)
    rejection_records = list(rejected or [])
    provider_failures = [
        dict(event)
        for event in (provider_events or [])
        if event.get("http_status") not in {200, None}
    ]
    rate_limit_events = [
        event for event in (provider_events or []) if event.get("http_status") == 429
    ]
    other_provider_failures = [
        event for event in provider_failures if event.get("http_status") != 429
    ]
    rejection_html = "\n".join(
        "<li><strong>"
        + html.escape(str(item.get("asset_id", "candidate")))
        + " — "
        + html.escape(str(item.get("query", "unknown query")))
        + "</strong>: "
        + html.escape(str(item.get("reason", "no reason recorded")))
        + "</li>"
        for item in rejection_records
    )
    rate_limit_html = "\n".join(_event_html(item) for item in rate_limit_events)
    provider_failure_html = "\n".join(_event_html(item) for item in other_provider_failures)
    css = """<style>
body { margin:0; background:#0d1014; color:#f2f0eb; font:16px/1.5 system-ui,sans-serif; }
main { max-width:1500px; margin:auto; padding:32px; }
h1 { font-family:Georgia,serif; font-weight:400; }
.intro { color:#bbc3cb; max-width:70ch; }
.grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:20px; }
article { background:#171c22; border:1px solid #303842; border-radius:14px; overflow:hidden; }
.preview { width:100%; aspect-ratio:9/12; object-fit:cover; background:#090b0e; }
.meta { padding:18px; }
h2 { font-size:18px; margin:0 0 10px; }
a { color:#91d1ca; }
.score { color:#e9c99b; }
ul { padding-left:20px; }
pre { white-space:pre-wrap; overflow-wrap:anywhere; background:#0e1217; padding:10px;
      border-radius:8px; font-size:12px; }
.attribution { margin:28px 0; color:#c3ccd3; }
@media(max-width:500px) { main { padding:16px; } }
</style>"""
    body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReelStudio background discovery review</title>{css}</head><body><main>
<h1>Background discovery review</h1>
<p class="intro">Discovered Pixabay video and Pixabay/Openverse photo candidates. Suitability values
combine provider-title/tag overlap and technical crop estimates. They do not prove scene content,
visual relevance, negative space, subject position, or licensing rights. Review each source and
required attribution before use. Automated metadata filtering is shown separately from sampled-frame
inspection and owner visual approval; provider tags alone are not visual confirmation.</p>
<p class="attribution">Provider listings link to <a href="https://pixabay.com/">Pixabay</a> or
<a href="https://openverse.org/">Openverse</a>. Search results are cached locally. This private
gallery is not a public stock library.</p>
<p>Candidate records: {len(candidates)}. Assets are not production eligible until manually
accepted.</p>
<section class="grid">{cards}</section>
<h2>Automated candidate rejections</h2>
<p>These records describe metadata or technical gates. They do not imply that every rejected item
was visually inspected.</p>
<details><summary>{len(rejection_records)} candidate rejection records</summary>
<ul>{rejection_html or "<li>No candidate rejections recorded.</li>"}</ul></details>
<h2>Provider rate-limit events</h2>
<details><summary>{len(rate_limit_events)} HTTP 429 events</summary>
<ul>{rate_limit_html or "<li>No rate-limit errors recorded.</li>"}</ul></details>
<h2>Other provider failures</h2>
<details><summary>{len(other_provider_failures)} provider errors</summary>
<ul>{provider_failure_html or "<li>No other provider errors recorded.</li>"}</ul></details>
</main></body></html>"""
    index = target / "index.html"
    index.write_text(body, encoding="utf-8")
    report = {
        "candidate_count": len(candidates),
        "accepted_count": sum(item.review_status == "accepted" for item in candidates),
        "rejected_count": sum(item.review_status == "rejected" for item in candidates),
        "downloaded_count": sum(item.file_path is not None for item in candidates),
        "candidates": [candidate.to_dict() for candidate in candidates],
        "candidate_rejections": rejection_records,
        "rate_limit_events": rate_limit_events,
        "provider_failures": provider_failures,
        "failed_searches_and_rejections": [*rejection_records, *provider_failures],
        "provider_events": provider_events or [],
        "review_boundary": (
            "Automated filtering uses provider metadata and local technical checks. "
            "Sampled-frame inspection is recorded in candidate warnings; neither establishes "
            "full semantic suitability. Owner visual approval is a separate review step."
        ),
    }
    (target / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return index


def _event_html(event: dict[str, object]) -> str:
    status = html.escape(str(event.get("http_status", "network")))
    provider = html.escape(str(event.get("provider", "provider")))
    timestamp = html.escape(str(event.get("created_at", "time not recorded")))
    query = html.escape(str(event.get("query", "unknown query")))
    message = html.escape(str(event.get("message", "no diagnostic message")))
    headers = html.escape(json.dumps(event.get("rate_headers", {}), ensure_ascii=False))
    return (
        f"<li><strong>{provider} HTTP {status}</strong> — {timestamp}; query: {query}; "
        f"{message}; rate headers: <code>{headers}</code></li>"
    )


def _card(root: Path, candidate: BackgroundCandidate) -> str:
    listing = html.escape(candidate.listing_url, quote=True)
    creator_url = html.escape(candidate.creator_url, quote=True)
    creator = html.escape(candidate.creator)
    relative_path: str | None = None
    if candidate.file_path:
        try:
            media_path = Path(candidate.file_path).resolve()
            media_path.relative_to(root)
            relative_path = media_path.relative_to(root).as_posix()
        except (OSError, ValueError):
            relative_path = None
    if relative_path:
        encoded = quote(relative_path, safe="/-._")
        source = f"../../../../{encoded}"
        if candidate.media_kind == "video":
            preview = (
                '<video class="preview" controls preload="metadata" playsinline '
                f'src="{source}"></video>'
            )
        else:
            preview = (
                '<img class="preview" loading="lazy" '
                f'src="{source}" alt="Downloaded background preview">'
            )
    else:
        preview = '<div class="preview" aria-label="No local preview downloaded"></div>'
    reasons = "".join(f"<li>{html.escape(item)}</li>" for item in candidate.suitability_reasons)
    warnings = "".join(f"<li>{html.escape(item)}</li>" for item in candidate.warnings)
    tags = html.escape(", ".join(candidate.tags)) or "none"
    concept = html.escape(
        candidate.creative_concept or candidate.category or "No brief concept recorded"
    )
    title = html.escape(candidate.title)
    source_name = html.escape(candidate.source_name or candidate.provider)
    source_category = html.escape(candidate.source_category)
    attribution = html.escape(candidate.attribution)
    technical = html.escape(json.dumps(candidate.technical, ensure_ascii=False, indent=2))
    duration = f" | {candidate.duration_seconds:g}s" if candidate.duration_seconds else ""
    license_url = html.escape(candidate.license_url, quote=True)
    parts = [
        "<article>",
        preview,
        '<div class="meta">',
        f"<h2>{concept}</h2>",
        f"<p><strong>Provider title:</strong> {title or 'not provided'}</p>",
        f"<p><strong>Catalog/source:</strong> {source_name}</p>",
        f"<p><strong>Media type:</strong> "
        f"{source_category or 'provider category not reported'}</p>",
        f'<div class="score">Suitability {candidate.suitability_score:.3f} | '
        f"{candidate.media_kind} | {candidate.width}x{candidate.height}{duration}</div>",
        f'<p><a href="{listing}" target="_blank" rel="noopener">Source listing</a> | '
        f'Creator: <a href="{creator_url}" target="_blank" rel="noopener">{creator}</a>'
        f" | Provider: {html.escape(candidate.provider)}</p>",
        f"<p>Status: {html.escape(candidate.review_status)}. Manual review required.</p>",
        f"<p><strong>Search query:</strong> {html.escape(candidate.query)}</p>",
        f"<p><strong>Provider tags:</strong> {tags}</p>",
        f"<strong>Reasons</strong><ul>{reasons or '<li>None recorded.</li>'}</ul>",
        f"<strong>Warnings</strong><ul>{warnings or '<li>None recorded.</li>'}</ul>",
        f"<details><summary>Technical inspection</summary><pre>{technical}</pre></details>",
        f'<p><a href="{license_url}" target="_blank" rel="noopener">'
        f"{html.escape(candidate.license_name)} license information</a></p>",
        (f"<p><strong>Attribution:</strong> {attribution}</p>" if attribution else ""),
        "</div></article>",
    ]
    return "\n".join(parts)
