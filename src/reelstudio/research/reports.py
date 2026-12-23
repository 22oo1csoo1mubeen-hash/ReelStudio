"""Private, source-attributed research review reports."""

# HTML fragments are intentionally kept readable as single logical template lines.
# Ruff checks all other report code; generated markup is covered by report tests.
# ruff: noqa: E501

from __future__ import annotations

import html
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from reelstudio.research.engine import ResearchEngine
from reelstudio.research.models import ResearchEvidence
from reelstudio.research.watchlist import CreatorWatchlist


def write_research_report(root: Path, run_id: str, output: Path | None = None) -> Path:
    """Write a local HTML report, separating recent evidence from exclusions/history."""
    engine = ResearchEngine(root)
    run = next((item for item in engine.list_runs(limit=100) if item["run_id"] == run_id), None)
    if run is None:
        raise ValueError("Research run was not found in the local database.")
    meta_run = "meta_business_discovery" in run["summary"].get("providers", {})
    all_evidence = engine.store.evidence_all() if meta_run else engine.evidence_for_run(run_id)
    run_evidence = engine.evidence_for_run(run_id)
    destination = output or (
        root / "references" / "reports" / "internet-research" / "phase13-review" / "index.html"
    )
    destination = destination.resolve()
    if not destination.is_relative_to(root.resolve()):
        raise ValueError("Research report must be written inside the project directory.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    meta_items = [item for item in all_evidence if item.provider == "meta_business_discovery"]
    now = datetime.now(UTC)
    age_groups: dict[str, list[ResearchEvidence]] = {
        "7 days": [],
        "14 days": [],
        "30 days": [],
        "historical": [],
        "unknown": [],
    }
    for item in meta_items:
        age = _age_days(item.published_at, now)
        if age is None:
            age_groups["unknown"].append(item)
        elif age <= 7:
            age_groups["7 days"].append(item)
        elif age <= 14:
            age_groups["14 days"].append(item)
        elif age <= 30:
            age_groups["30 days"].append(item)
        else:
            age_groups["historical"].append(item)
    relevant = [item for item in meta_items if item.relevance in {"relevant", "possible"}]
    recent = [
        item
        for item in relevant
        if _age_days(item.published_at, now) is not None and _age_days(item.published_at, now) <= 30
    ]
    historical = [
        item
        for item in relevant
        if item not in recent
        and _age_days(item.published_at, now) is not None
        and _age_days(item.published_at, now) > 30
    ]
    unknown_date = [item for item in relevant if _age_days(item.published_at, now) is None]
    excluded = [item for item in meta_items if item.relevance not in {"relevant", "possible"}]
    rss_items = [item for item in all_evidence if item.provider != "meta_business_discovery"]

    current_counts = _creator_counts(recent)
    language_counts = _counts(item.language or "Unknown" for item in relevant)
    category_counts = _counts(category for item in relevant for category in item.categories)
    last_summary = run["summary"]
    provider = last_summary.get("providers", {}).get("meta_business_discovery", {})
    error_codes = {
        str(item.get("code"))
        for item in last_summary.get("errors", [])
        if item.get("provider") == "meta_business_discovery"
    }
    token_result = (
        "Meta returned token_expired_or_invalid despite the owner's debugger showing valid; API access is not verified."
        if "token_expired_or_invalid" in error_codes
        else (
            "Latest native run successfully read metadata from "
            f"{provider.get('accounts_accessible', 0)} Business Discovery accounts; this verifies "
            "request-time usability, not future validity."
            if provider.get("accounts_accessible", 0) > 0
            else "Type/expiry are owner-reported; latest result is in the run summary."
        )
    )
    status_html = _watchlist_table(CreatorWatchlist(engine.root).list())

    meta_sections = []
    if meta_run:
        meta_sections = [
            "<h2>Run and consolidated counts</h2>",
            "<p>Latest-run received, saved, skipped and request counts below are not totals for the retained store. "
            "Consolidated totals count unique active media IDs within this local database.</p>",
            _stats_table(
                [
                    (
                        "Latest run: candidates attempted",
                        provider.get("eligible_accounts_queried", 0),
                    ),
                    ("Latest run: accounts accessible", provider.get("accounts_accessible", 0)),
                    ("Latest run: API records received", provider.get("items_received", 0)),
                    ("Latest run: new unique records saved", provider.get("evidence_saved", 0)),
                    (
                        "Latest run: duplicate records skipped",
                        last_summary.get("duplicate_count", 0),
                    ),
                    ("Latest run: API requests", provider.get("request_count", 0)),
                    ("Token lifecycle result", token_result),
                    ("Consolidated active unique Meta records", len(meta_items)),
                    ("Consolidated possible/relevant captions", len(relevant)),
                    ("Consolidated unrelated and tag-only records", len(excluded)),
                ]
            ),
            "<h2>Publication age by actual timestamp</h2>",
            "<p>Age is calculated from provider publication timestamps, never retrieval time. The 7-day, "
            "14-day and 30-day rows are cumulative. Older entries are historical inspiration, and missing "
            "timestamps remain unknown rather than current.</p>",
            _stats_table(
                [
                    ("Published within 7 days (all Meta records)", len(age_groups["7 days"])),
                    (
                        "Published within 7 days (possible/relevant)",
                        sum(
                            _age_days(i.published_at, now) is not None
                            and _age_days(i.published_at, now) <= 7
                            for i in relevant
                        ),
                    ),
                    (
                        "Published within 14 days (all Meta records)",
                        len(age_groups["7 days"]) + len(age_groups["14 days"]),
                    ),
                    (
                        "Published within 14 days (possible/relevant)",
                        sum(
                            _age_days(i.published_at, now) is not None
                            and _age_days(i.published_at, now) <= 14
                            for i in relevant
                        ),
                    ),
                    (
                        "Published within 30 days (all Meta records)",
                        sum(len(age_groups[key]) for key in ("7 days", "14 days", "30 days")),
                    ),
                    ("Published within 30 days (possible/relevant)", len(recent)),
                    ("Older than 30 days (historical inspiration)", len(age_groups["historical"])),
                    ("Relevant with unknown publication date", len(unknown_date)),
                ]
            ),
            "<h2>Creator and caption-language diversity</h2>",
            "<p>Before this refinement, the reviewed baseline had 17 possible/relevant records within "
            "30 days concentrated in two creators, and the starter watchlist mainly covered poetry/shayari. "
            "The table below shows the current retained distribution after adding reported humour and "
            "work-life candidate sources; only API-verified accounts and substantive captions count as "
            "collected evidence.</p>",
            _stats_table(
                [
                    ("Before: recent relevant records", 17),
                    ("Before: creators represented in recent relevant set", 2),
                    ("Current: recent relevant records", len(recent)),
                    ("Current: creators represented in recent relevant set", len(current_counts)),
                    (
                        "Current: API-accessible watchlist accounts",
                        sum(
                            item.get("qualification_status") == "verified_professional_accessible"
                            for item in CreatorWatchlist(engine.root).list()
                        ),
                    ),
                ]
            ),
            "<p>Creator counts below use recent possible/relevant captions only. Language values are "
            "local script/marker heuristics, not verified creator language declarations.</p>",
            _stats_table(
                [
                    *(
                        (f"Recent relevant records: @{name}", count)
                        for name, count in current_counts.items()
                    ),
                    *(
                        (f"Caption language: {name}", count)
                        for name, count in language_counts.items()
                    ),
                    *(
                        (f"Caption category (overlapping): {name}", count)
                        for name, count in category_counts.items()
                    ),
                ]
            ),
            "<h2>Accessible-account watchlist</h2>",
            "<p>Candidate descriptions below preserve discovery provenance. Meta accessibility is "
            "established only by a successful Business Discovery call; listed editorial languages and "
            "topics are not verified by the API result.</p>",
            status_html,
            "<h2>Recent creative evidence — published within 30 days</h2>",
            "<p>Only substantive, caption-matched possible/relevant entries appear here. These are "
            "caption-based observations, not visual analysis or audience sentiment. No media was fetched.</p>",
            _cards(recent),
            "<details><summary>Historical inspiration (older than 30 days)</summary>",
            _cards(historical),
            "</details><details><summary>Relevant captions with unknown publication dates</summary>",
            _cards(unknown_date),
            "</details><details><summary>Rejected and tag-only Meta records</summary>",
            "<p>Preserved here for audit; excluded from creative-evidence counts. Hashtags such as viral, "
            "trending or reels do not prove relevance or popularity.</p>",
            _cards(excluded),
            "</details>",
            "<h2>Provider boundary and lifecycle</h2>",
            "<p>Business Discovery is a curated-account metadata endpoint, not global search. Fields "
            "include captions, source permalinks, publication timestamps, Reel classification and available "
            "provider-reported like/comment/view metrics. Caption text does not establish displayed text, "
            "typography, visuals, composition or audience sentiment. No media download or AI processing occurs.</p>",
            "<p>Meta Platform Data includes derived data under Meta’s documentation. Evidence and labels "
            "expire after 30 days when a research/report command runs; this is not a timed background job. "
            "SQLite enables secure-delete and expiry cleanup checkpoints/compacts the database, but the "
            "database is not encrypted by the application. Custom exported reports must be deleted manually. "
            "No unattended collection is enabled.</p>",
            "<p><b>Token lifecycle:</b> the owner reports that Meta's Access Token Debugger shows a valid "
            "User token, existing required permissions and ReelStudio Page authorization. Owner-reported "
            "expiry is 2027-02-21 14:42:51 UTC; data-access expiry is 2027-03-23 16:32:12 UTC. After one "
            "earlier Graph code-190 response, a minimal native Python request using the same local loader "
            "returned the expected Blue Bottle account fields, and the existing provider succeeded with its "
            "full configured media-field list. The latest bounded niche run then successfully reached four "
            "accounts. The code-190 subcode/message was not retained by that earlier implementation, so its "
            "exact cause cannot be recovered; the failure did not reproduce. API success proves request-time "
            "usability only. No automatic refresh is implemented; the owner must renew/re-authorize before "
            "expiry or if invalidated, using Meta's documented flow, then update ignored `.env.local`. Never "
            "put the token in this report.</p>",
            "<p><b>Access/compliance:</b> owner-reported app mode is Development. App Review/advanced access "
            "is relevant if expanding beyond permitted app-role users; exact obligations depend on the app’s "
            "permissions and access level. Meta’s data-handling guidance includes derived data and tokens; "
            "the exact DPA obligation is unverified. Development functionality remains read-only and manual.</p>",
            "<ul><li><a href='https://developers.facebook.com/docs/resp-plat-initiatives/app-review/introduction/'>Meta App Review and access</a></li>"
            "<li><a href='https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/data-handling-questions/faqs/'>Meta Platform Data definition and data handling</a></li>"
            "<li><a href='https://developers.facebook.com/docs/facebook-login/guides/access-tokens/debugging/'>Meta token debugger</a></li>"
            "<li><a href='https://developers.facebook.com/documentation/facebook-login/guides/access-tokens/get-long-lived'>Meta long-lived token guidance</a></li></ul>",
            "<h2>Supplementary public research</h2>",
            "<p>Google Trends is search interest; YouTube Blog is publisher editorial material. Neither is "
            "Instagram engagement. RSS evidence stays separate below. YouTube Data API remains disabled. "
            "Tavily is not configured. No Google or Meta data was sent to an external AI provider.</p>",
            _cards(rss_items),
        ]
    else:
        meta_sections = [
            f"<h2>Retrieved evidence ({len(run_evidence)})</h2>",
            _cards(run_evidence),
        ]

    summary = html.escape(json.dumps(last_summary, ensure_ascii=False, indent=2))
    document = "\n".join(
        [
            "<!doctype html>",
            '<html lang="en"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            "<title>ReelStudio Phase 13 Instagram-First Signal Review</title>",
            "<style>body{max-width:1000px;margin:2rem auto;padding:0 1rem;font:16px/1.55 system-ui;color:#202124;background:#f7f5f0}"
            "article,pre{background:white;border:1px solid #dedbd3;border-radius:14px;padding:1.1rem;margin:1rem 0;overflow-wrap:anywhere}"
            "article h2{margin-top:0}a{color:#174ea6}table{border-collapse:collapse;width:100%;background:white;margin:1rem 0}"
            "td,th{text-align:left;border-bottom:1px solid #ddd;padding:.45rem}summary{cursor:pointer;font-weight:650;padding:.8rem}details{background:#fff;border-radius:12px;margin:1rem 0;padding:.5rem 1rem}</style></head><body>",
            "<h1>Phase 13: Instagram-First Signal Review</h1>",
            f"<p><b>Latest run:</b> {html.escape(run_id)} · <b>Status:</b> {html.escape(run['status'])} · <b>Started:</b> {html.escape(run['started_at'])}</p>",
            "<p>Caption evidence is metadata-only. Search interest, editorial RSS and direct Instagram metadata are distinct evidence classes. No audiovisual content was analyzed.</p>",
            "<h2>Latest run summary</h2>",
            f"<pre>{summary}</pre>",
            *meta_sections,
            "</body></html>",
        ]
    )
    destination.write_text(document, encoding="utf-8")
    return destination


def _age_days(value: str | None, now: datetime) -> float | None:
    if not value:
        return None
    try:
        published = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if published.tzinfo is None:
        return None
    return max(0.0, (now - published.astimezone(UTC)).total_seconds() / 86400)


def _counts(values) -> dict[str, int]:
    result: dict[str, int] = {}
    for value in values:
        result[value] = result.get(value, 0) + 1
    return dict(sorted(result.items(), key=lambda pair: (-pair[1], pair[0])))


def _creator_counts(items: list[ResearchEvidence]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        match = re.search(r"@([A-Za-z0-9._]+)", item.title)
        if match:
            counts[match.group(1)] = counts.get(match.group(1), 0) + 1
    return dict(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))


def _stats_table(rows: list[tuple[str, object]]) -> str:
    return (
        "<table><tbody>"
        + "".join(
            f"<tr><th>{html.escape(str(label))}</th><td>{html.escape(str(value))}</td></tr>"
            for label, value in rows
        )
        + "</tbody></table>"
    )


def _watchlist_table(items: list[dict]) -> str:
    rows = "".join(
        "<tr>"
        f"<td>@{html.escape(str(item.get('username', '')))}</td>"
        f"<td>{html.escape(str(item.get('qualification_status', 'candidate_unverified')))}</td>"
        f"<td>{html.escape(', '.join(item.get('languages', [])))}</td>"
        f"<td>{html.escape(', '.join(item.get('categories', [])))}</td>"
        f"<td>{html.escape(str(item.get('provenance_note', '')))}</td>"
        f"<td>{html.escape(str(item.get('last_failure_reason') or '—'))}</td></tr>"
        for item in items
    )
    return (
        "<table><thead><tr><th>Account</th><th>API status</th><th>Reported languages</th><th>Candidate subjects</th><th>Discovery source</th><th>Last failure</th></tr></thead><tbody>"
        + rows
        + "</tbody></table>"
    )


def _cards(items: list[ResearchEvidence]) -> str:
    return "".join(_evidence_card(item) for item in items) or "<p>No records in this section.</p>"


def _evidence_card(item: ResearchEvidence) -> str:
    metrics = "".join(
        f"<li>{html.escape(metric.name)}: {html.escape(metric.value)} — {html.escape(metric.meaning)}; observed {html.escape(metric.observed_at)}</li>"
        for metric in item.popularity_metrics
    )
    source_url = html.escape(item.source_url, quote=True)
    return (
        "<article>"
        f"<h2>{html.escape(item.title)}</h2>"
        f"<p><b>Provider/evidence type:</b> {html.escape(item.provider)} · {html.escape(item.source_type)}</p>"
        f"<p><b>Caption relevance:</b> {html.escape(item.relevance)} — {html.escape(item.relevance_basis)}</p>"
        f"<p><b>Caption language heuristic:</b> {html.escape(item.language or 'unknown')}</p>"
        f"<p><b>Published:</b> {html.escape(item.published_at or 'unknown')} · <b>Observed:</b> {html.escape(item.observed_at or 'unknown')} · <b>Retrieved:</b> {html.escape(item.retrieved_at)}</p>"
        f"<p>{html.escape(item.summary or 'No caption/summary available.')}</p>"
        f"<p><a rel='noreferrer' href='{source_url}'>Open original source</a></p>"
        f"<ul>{metrics or '<li>No provider-reported metric available.</li>'}</ul>"
        "</article>"
    )
