"""Private, escaped HTML review gallery for exact generated candidate text."""

from __future__ import annotations

import html
from pathlib import Path

from reelstudio.creativity.calibration import load_examples
from reelstudio.creativity.store import ContentStore

_VERSION_ORDER = (
    ("phase10-content-v4", "Prompt v4 — owner-calibrated concepts + relevant examples"),
    ("phase10-content-v3", "Prompt v3 — targeted refinement (latest)"),
    ("phase10-content-v2", "Prompt v2 — multilingual pilot"),
    ("phase10-content-v1", "Prompt v1 — preserved baseline"),
)


def write_gallery(root: Path, output: Path | None = None) -> Path:
    target = (
        output
        or root / "references" / "reports" / "content-generation" / "phase10-review" / "index.html"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    candidates = ContentStore(root).candidates()
    by_version: dict[str, list[dict[str, object]]] = {}
    for item in candidates:
        by_version.setdefault(str(item.get("prompt_version", "unknown")), []).append(item)

    sections = []
    ordered_versions = [*(_VERSION_ORDER), *((version, version) for version in by_version)]
    seen: set[str] = set()
    for version, label in ordered_versions:
        if version in seen or version not in by_version:
            continue
        seen.add(version)
        entries = by_version[version]
        usable = sum(item.get("record_status") == "usable" for item in entries)
        cards_by_language: dict[str, list[dict[str, object]]] = {}
        for item in entries:
            cards_by_language.setdefault(str(item.get("language", "Unknown")), []).append(item)
        groups = []
        for language, language_entries in sorted(cards_by_language.items()):
            cards = []
            for item in language_entries:
                status = str(item.get("record_status", "unknown"))
                cards.append(
                    '<article class="card"><div class="text">'
                    + html.escape(str(item.get("display_text", ""))).replace("\n", "<br>")
                    + '</div><div class="meta">'
                    + html.escape(
                        " · ".join(
                            str(item.get(key, ""))
                            for key in (
                                "language",
                                "primary_category",
                                "format",
                                "emotional_tone",
                                "reading_time_seconds",
                            )
                        )
                    )
                    + f' sec · {html.escape(status)}</div><p class="intent">'
                    + html.escape(str(item.get("creative_intent", "")))
                    + '</p><p class="warnings">'
                    + html.escape("; ".join(item.get("warnings", [])))
                    + "</p></article>"
                )
            groups.append(f"<h3>{html.escape(language)}</h3>" + "".join(cards))
        sections.append(
            f'<section id="{html.escape(version)}"><h2>{html.escape(label)}</h2>'
            f'<p class="version-summary">{len(entries)} candidates · {usable} passed '
            f"deterministic usability checks · owner review pending</p>"
            + "".join(groups)
            + "</section>"
        )

    latest_count = len(by_version.get("phase10-content-v4", []))
    reference_cards = "".join(
        '<article class="card reference"><div class="meta">'
        + html.escape(f"{item['language']} · {item['id']}")
        + '</div><div class="text">'
        + html.escape(item["text"]).replace("\n", "<br>")
        + '</div><p class="intent">Owner-approved calibration example; not generated output.</p>'
        + "</article>"
        for item in load_examples(root)
    )
    page = (
        """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Cache-Control" content="no-store">
<title>ReelStudio Phase 10 Content Review</title><style>
body{margin:0;background:#101319;color:#f5f2eb;font:16px/1.6 system-ui,sans-serif}
main{max-width:1000px;margin:auto;padding:32px 20px}
h1{font:400 38px Georgia}h2{font:500 25px Georgia;margin-top:48px}
h3{font:500 18px system-ui;color:#d9bd87;margin-top:28px}
.summary{background:#262b35;border-left:4px solid #d6b570;border-radius:6px;padding:16px 20px}
.version-summary,.meta,.intent,.warnings{color:#adb5c2;font-size:13px}
.card{background:#1b2029;border:1px solid #343a45;border-radius:14px;padding:24px;margin:14px 0}
.reference{border-color:#89744f;background:#211f1b}
.text{font:400 clamp(22px,4vw,34px)/1.45 Georgia,serif;white-space:normal}
.warnings{color:#e7bb72}
</style><main><h1>Phase 10 · Content Review</h1>
<p>Prompt versions remain separate. The newest owner-calibrated direction appears first.</p>
"""
        + f'<p class="summary">Latest prompt v4 calibration: {latest_count} candidates. '
        + "All saved candidate versions are shown below with language and category.</p>"
        + "<section><h2>Owner-approved calibration examples</h2>"
        + "<p>Owner calibration references for naturalness and variety; not candidate output.</p>"
        + reference_cards
        + "</section>"
        + "".join(sections)
        + "</main></html>"
    )
    target.write_text(page, encoding="utf-8")
    return target
