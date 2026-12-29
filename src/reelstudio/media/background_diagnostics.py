"""Private provider and background-inventory diagnostic report generator (JSON + HTML).

Writes under `references/reports/background-providers/` (gitignored).
Never prints or writes API keys or secret values — only boolean credential presence.
"""

from __future__ import annotations

import html
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reelstudio.media.background_library import BackgroundLibrary
from reelstudio.media.background_memory import BackgroundMemory
from reelstudio.media.background_providers import load_local_api_key
from reelstudio.media.background_settings import load_background_settings

_PROVIDER_CATALOG: tuple[dict[str, str], ...] = (
    {
        "name": "pixabay",
        "label": "Pixabay",
        "category": "B — Free API key",
        "media": "Photos (<=1280px std key) & Videos (up to 4K)",
        "key_env": "PIXABAY_API_KEY",
        "quota": "~100 req/60s, 5k/hr; 24h cache required",
    },
    {
        "name": "wikimedia",
        "label": "Wikimedia Commons",
        "category": "A — No key required",
        "media": "Photos & WebM/MP4 Videos (CC0/PD/CC BY/CC BY-SA)",
        "key_env": "",
        "quota": "Polite User-Agent rate limit; transient cirrussearch busy",
    },
    {
        "name": "nasa",
        "label": "NASA Image & Video Library",
        "category": "A — No key required",
        "media": "Photos & Videos (Public Domain, skies/Earth/twilight)",
        "key_env": "",
        "quota": "Public API; no implied NASA endorsement",
    },
    {
        "name": "archive",
        "label": "Internet Archive",
        "category": "A — No key required",
        "media": "Videos (strict PD/CC0/CC BY/CC BY-SA filter)",
        "key_env": "",
        "quota": "Public API; rejects NC/ND & meeting/news titles",
    },
    {
        "name": "openverse",
        "label": "Openverse",
        "category": "A — No key required",
        "media": "Photos (CC0 / CC BY)",
        "key_env": "",
        "quota": "Strict anonymous quota; many items <1080x1920 crop",
    },
    {
        "name": "coverr",
        "label": "Coverr",
        "category": "B — Free API key (awaiting)",
        "media": "HD/4K Videos (skips sponsored partner clips)",
        "key_env": "COVERR_API_KEY",
        "quota": "50 req/hr demo tier, no card; app-level credit",
    },
    {
        "name": "unsplash",
        "label": "Unsplash",
        "category": "B — Free API key (awaiting)",
        "media": "Photos (ephemeral fetch + tracking ping required)",
        "key_env": "UNSPLASH_ACCESS_KEY",
        "quota": "50 req/hr demo tier, no card; no permanent mirror",
    },
    {
        "name": "pexels",
        "label": "Pexels",
        "category": "C — Free key (new issuance paused)",
        "media": "Photos & Videos",
        "key_env": "PEXELS_API_KEY",
        "quota": "200 req/hr, 20k/mo (when key available)",
    },
)


def build_diagnostics_data(project_root: Path) -> dict[str, Any]:
    root = project_root.resolve()
    settings = load_background_settings(root)
    memory = BackgroundMemory(
        root,
        cooldown_reels=settings.cooldown_reels,
        allow_reuse_after_cooldown=settings.allow_reuse_after_cooldown,
    )
    library = BackgroundLibrary(root)
    all_assets = library.list()
    downloaded = [a for a in all_assets if a.file_path and Path(a.file_path).is_file()]
    inv = memory.inventory_summary(downloaded_assets=downloaded)
    metrics = memory.provider_metrics()

    bg_root = root / "assets" / "backgrounds"
    storage_bytes = (
        sum(p.stat().st_size for p in bg_root.rglob("*") if p.is_file()) if bg_root.is_dir() else 0
    )

    by_provider: dict[str, dict[str, int]] = {}
    for asset in downloaded:
        prov = str(asset.provider).casefold()
        entry = by_provider.setdefault(prov, {"photos": 0, "videos": 0, "bytes": 0})
        if asset.media_kind == "video":
            entry["videos"] += 1
        else:
            entry["photos"] += 1
        try:
            entry["bytes"] += Path(asset.file_path).stat().st_size
        except OSError:
            pass

    providers_report: list[dict[str, Any]] = []
    for spec in _PROVIDER_CATALOG:
        name = spec["name"]
        env_name = spec["key_env"]
        key_configured = bool(load_local_api_key(root, env_name)) if env_name else True
        st = metrics.get(name) or {}
        cooldown = library.cooldown_remaining(name)
        inv_entry = by_provider.get(name, {"photos": 0, "videos": 0, "bytes": 0})
        providers_report.append(
            {
                **spec,
                "configured_in_order": name in settings.providers,
                "credential_configured": key_configured if env_name else None,
                "available_now": key_configured and cooldown == 0,
                "cooldown_remaining_seconds": cooldown,
                "searches": int(st.get("searches", 0)),
                "search_ok": int(st.get("search_ok", 0)),
                "search_success_rate": st.get("search_success_rate"),
                "downloads": int(st.get("downloads", 0)),
                "download_ok": int(st.get("download_ok", 0)),
                "download_success_rate": st.get("download_success_rate"),
                "dup_rejects": int(st.get("dup_rejects", 0)),
                "quality_rejects": int(st.get("quality_rejects", 0)),
                "avg_latency_ms": st.get("avg_latency_ms"),
                "last_error": str(st.get("last_error") or ""),
                "last_used_at": st.get("last_used_at"),
                "local_photos": inv_entry["photos"],
                "local_videos": inv_entry["videos"],
                "local_mb": round(inv_entry["bytes"] / (1024 * 1024), 2),
            }
        )

    with memory.connect() as db:
        recent_searches = [
            dict(r)
            for r in db.execute(
                "SELECT provider, media_kind, query, page, sort_order, result_count, created_at "
                "FROM background_search_history ORDER BY search_id DESC LIMIT 20"
            ).fetchall()
        ]
        recent_usage = [
            dict(r)
            for r in db.execute(
                "SELECT l.seq, l.asset_id, f.provider, l.reel_id, l.source_mode, "
                "l.transformation_recipe, l.used_at "
                "FROM background_usage_ledger l "
                "JOIN background_source_families f ON f.family_id = l.family_id "
                "ORDER BY l.seq DESC LIMIT 20"
            ).fetchall()
        ]
        consumed_families = int(
            db.execute(
                "SELECT COUNT(*) FROM background_source_families WHERE last_used_seq IS NOT NULL"
            ).fetchone()[0]
        )

    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "policy": {
            "fresh_discovery_primary": settings.fresh_discovery_primary,
            "allow_reuse_after_cooldown": settings.allow_reuse_after_cooldown,
            "cooldown_reels": settings.cooldown_reels,
            "max_search_requests_per_run": settings.max_search_requests_per_run,
            "max_downloads_per_run": settings.max_downloads_per_run,
            "library_max_mb": settings.library_max_mb,
            "prune_unused_cache_days": settings.prune_unused_cache_days,
        },
        "storage": {
            "used_mb": round(storage_bytes / (1024 * 1024), 2),
            "limit_mb": settings.library_max_mb,
            "utilization_pct": round(
                (storage_bytes / (settings.library_max_mb * 1024 * 1024)) * 100, 1
            )
            if settings.library_max_mb
            else 0.0,
        },
        "inventory": {**inv, "consumed_source_families": consumed_families},
        "providers": providers_report,
        "recent_searches": recent_searches,
        "recent_usage": recent_usage,
    }


def write_diagnostics_report(
    project_root: Path, *, output_dir: Path | None = None
) -> tuple[Path, Path]:
    target = (
        output_dir
        if output_dir is not None
        else project_root.resolve() / "references" / "reports" / "background-providers"
    )
    target.mkdir(parents=True, exist_ok=True)
    data = build_diagnostics_data(project_root)
    json_path = target / "diagnostics.json"
    html_path = target / "index.html"
    json_path.write_text(json.dumps(data, indent=2, sort_keys=False), encoding="utf-8")
    html_path.write_text(_render_html(data), encoding="utf-8")
    return json_path, html_path


def _render_html(data: dict[str, Any]) -> str:
    inv = data["inventory"]
    pol = data["policy"]
    st = data["storage"]
    rows = []
    for p in data["providers"]:
        if p["credential_configured"] is None:
            cred = '<span class="badge ok">No key needed</span>'
        elif p["credential_configured"]:
            cred = '<span class="badge ok">Key set</span>'
        else:
            cred = '<span class="badge wait">Awaiting key</span>'
        sr = (
            f"{p['search_success_rate'] * 100:.0f}%"
            if p["search_success_rate"] is not None
            else "—"
        )
        dr = (
            f"{p['download_success_rate'] * 100:.0f}%"
            if p["download_success_rate"] is not None
            else "—"
        )
        lat = f"{p['avg_latency_ms']:.0f} ms" if p["avg_latency_ms"] is not None else "—"
        err = html.escape(p["last_error"]) if p["last_error"] else "—"
        rows.append(
            f"<tr>"
            f"<td><strong>{html.escape(p['label'])}</strong><br><small>{html.escape(p['category'])}</small></td>"
            f"<td>{html.escape(p['media'])}</td>"
            f"<td>{cred}</td>"
            f"<td>{p['searches']} ({sr})</td>"
            f"<td>{p['downloads']} ({dr})</td>"
            f"<td>{p['dup_rejects']} / {p['quality_rejects']}</td>"
            f"<td>{lat}</td>"
            f"<td>{p['local_photos']} img / {p['local_videos']} vid ({p['local_mb']} MB)</td>"
            f"<td class='err'>{err}</td>"
            f"</tr>"
        )
    search_rows = (
        "".join(
            f"<tr><td>{html.escape(s['provider'])}</td><td>{html.escape(s['media_kind'])}</td>"
            f"<td>{html.escape(s['query'])}</td>"
            f"<td>p{s['page']} ({html.escape(s['sort_order'])})</td>"
            f"<td>{s['result_count']}</td><td>{html.escape(s['created_at'])}</td></tr>"
            for s in data["recent_searches"]
        )
        or "<tr><td colspan='6'>No searches recorded yet.</td></tr>"
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>ReelStudio — Multi-Provider Background Diagnostics</title>
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#0f1115;
  color:#e6e8ec;margin:0;padding:24px;line-height:1.45}}
h1,h2{{margin:0 0 12px}} h2{{margin-top:28px;font-size:18px;color:#cbd5e1}}
.sub{{color:#94a3b8;font-size:13px;margin-bottom:20px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));
  gap:12px;margin-bottom:20px}}
.card{{background:#171b22;border:1px solid #262c36;border-radius:10px;padding:14px}}
.card .k{{font-size:12px;color:#94a3b8}} .card .v{{font-size:22px;font-weight:600;margin-top:4px}}
table{{width:100%;border-collapse:collapse;background:#171b22;border:1px solid #262c36;
  border-radius:10px;overflow:hidden;font-size:13px}}
th,td{{padding:9px 10px;border-bottom:1px solid #232934;text-align:left;vertical-align:top}}
th{{background:#1e232c;color:#cbd5e1;font-weight:600}}
.badge{{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600}}
.ok{{background:#064e3b;color:#6ee7b7}} .wait{{background:#451a03;color:#fcd34d}}
.err{{max-width:220px;color:#fca5a5;font-size:12px}} small{{color:#94a3b8}}
</style></head><body>
<h1>ReelStudio — Multi-Provider Background Diagnostics</h1>
<div class="sub">Private local report · Generated {html.escape(data["generated_at"])} ·
Fresh discovery primary: <strong>{pol["fresh_discovery_primary"]}</strong> ·
Auto-recycle after cooldown: <strong>{pol["allow_reuse_after_cooldown"]}</strong> ·
Min cooldown: <strong>{pol["cooldown_reels"]} Reels</strong></div>
<div class="cards">
  <div class="card"><div class="k">Unused Eligible Images</div>
    <div class="v">{inv["unused_eligible_images"]}</div></div>
  <div class="card"><div class="k">Unused Eligible Videos</div>
    <div class="v">{inv["unused_eligible_videos"]}</div></div>
  <div class="card"><div class="k">Consumed Families (Retired)</div>
    <div class="v">{inv["consumed_source_families"]}</div></div>
  <div class="card"><div class="k">Under Cooldown</div>
    <div class="v">{inv["under_cooldown"]}</div></div>
  <div class="card"><div class="k">Quarantined Legacy</div>
    <div class="v">{inv["quarantined"]}</div></div>
  <div class="card"><div class="k">Storage Used</div>
    <div class="v">{st["used_mb"]} / {st["limit_mb"]} MB</div></div>
  <div class="card"><div class="k">Current Reel Seq</div>
    <div class="v">{inv["current_reel_sequence"]}</div></div>
</div>
<h2>Integrated Providers (8)</h2>
<table><thead><tr>
<th>Provider</th><th>Media</th><th>Credentials</th><th>Searches (OK%)</th>
<th>Downloads (OK%)</th><th>Dup / Qual Rejects</th><th>Avg Latency</th>
<th>Local Reserve</th><th>Last Error</th>
</tr></thead><tbody>{"".join(rows)}</tbody></table>
<h2>Recent Searches</h2>
<table><thead><tr><th>Provider</th><th>Kind</th><th>Query</th><th>Cursor</th><th>Results</th><th>Timestamp</th></tr></thead><tbody>{search_rows}</tbody></table>
</body></html>
"""
