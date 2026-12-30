"""Deterministic background asset attribution and credit resolver.

Verified against official provider and Creative Commons license documentation (2026-12-30):
  - Pixabay Content License (https://pixabay.com/service/license-summary/):
      Commercial & modified use allowed; attribution NOT required (optional appreciation).
  - Pexels License (https://www.pexels.com/license/):
      Commercial & modified use allowed; attribution NOT required (optional appreciation).
  - NASA Image & Video Library (public domain, no implied endorsement):
      Attribution NOT required.
  - Coverr (https://coverr.co/license):
      Website downloads do not require attribution; Free/Demo API tier requires an app-level
      link ("Videos by Coverr" -> coverr.co) -> ATTRIBUTION_REQUIRES_LINK.
  - Unsplash API (https://help.unsplash.com/en/articles/2511315-guideline-attribution):
      API use strictly requires photographer + Unsplash + UTM referral links ->
      ATTRIBUTION_REQUIRES_LINK.
  - Creative Commons CC0 / Public Domain / PDM:
      ATTRIBUTION_NOT_REQUIRED.
  - Creative Commons CC BY / CC BY-SA (3.0 / 4.0):
      Requires author, title (if supplied), source link, license link, and modification notice
      (plus ShareAlike disclosure for BY-SA) -> ATTRIBUTION_REQUIRES_LINK.
  - Creative Commons NC / ND variants:
      Non-commercial or No-Derivatives terms conflict with commercial/transformed Reels ->
      USAGE_NOT_PERMITTED.

Never invents creator names, handles, titles, URLs, or permissions. Never strips legally
required links silently. Attribution status is separate from owner production authorization.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

AttributionStatus = Literal[
    "ATTRIBUTION_NOT_REQUIRED",
    "ATTRIBUTION_REQUIRED",
    "ATTRIBUTION_REQUIRES_LINK",
    "ATTRIBUTION_REVIEW_REQUIRED",
    "USAGE_NOT_PERMITTED",
]

_POLICY_VERSION = "2026-12-30-official-v2"
_FORMAL_ACK_LINES = (
    "We sincerely appreciate and credit the original creator for the background visual "
    "used in this Reel.\n"
    "All rights to the background media remain with its respective owner:"
)
_CC_LICENSE_URL_MAP = {
    "cc by 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "cc by 3.0": "https://creativecommons.org/licenses/by/3.0/",
    "cc by 2.0": "https://creativecommons.org/licenses/by/2.0/",
    "cc by-sa 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "cc by-sa 3.0": "https://creativecommons.org/licenses/by-sa/3.0/",
    "cc by-sa 2.0": "https://creativecommons.org/licenses/by-sa/2.0/",
}
_GENERIC_CREATORS = frozenset(
    {"", "unknown", "not recorded", "unavailable", "anonymous", "none", "n/a", "author"}
)
_PROVIDER_DISPLAY = {
    "pixabay": "Pixabay",
    "pexels": "Pexels",
    "wikimedia": "Wikimedia Commons",
    "openverse": "Openverse",
    "nasa": "NASA Image & Video Library",
    "archive": "Internet Archive",
    "coverr": "Coverr",
    "unsplash": "Unsplash",
    "owner": "Owner-created",
    "local_owner": "Owner-created",
    "user_created": "Owner-created",
}


@dataclass(frozen=True)
class AssetAttribution:
    status: AttributionStatus
    asset_id: str
    provider: str
    source_display: str
    creator: str
    license_name: str
    license_url: str
    source_url: str
    title: str
    modified: bool
    plain_credit_text: str  # Short ready-to-copy text (NO unnecessary URLs)
    full_compliant_credit: str  # Includes required links/license/changes when mandated
    required_elements: tuple[str, ...] = field(default_factory=tuple)
    required_links: tuple[str, ...] = field(default_factory=tuple)
    missing_elements: tuple[str, ...] = field(default_factory=tuple)
    share_alike: bool = False
    policy_version: str = _POLICY_VERSION
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_background_credits(
    background: dict[str, Any] | None,
    *,
    transformation_lineage: dict[str, Any] | None = None,
    additional_assets: tuple[dict[str, Any], ...] = (),
) -> dict[str, Any]:
    """Resolve attribution status and copy-ready credits for the actual rendered background(s)."""
    assets = [bg for bg in [background, *additional_assets] if isinstance(bg, dict) and bg]
    if not assets:
        return _review_summary(
            "Background provenance metadata is missing; verify rights and attribution manually."
        )

    lineage = transformation_lineage if isinstance(transformation_lineage, dict) else {}
    modified = bool(
        lineage.get("derived_render_sha256") or lineage.get("treatment") or lineage.get("recipe_id")
    )
    resolved = [
        _resolve_single_asset(asset, lineage=lineage if idx == 0 else {}, modified=modified)
        for idx, asset in enumerate(assets)
    ]

    # Combine overall status conservatively (strictest obligation wins).
    severity = {
        "ATTRIBUTION_NOT_REQUIRED": 0,
        "ATTRIBUTION_REQUIRED": 1,
        "ATTRIBUTION_REQUIRES_LINK": 2,
        "ATTRIBUTION_REVIEW_REQUIRED": 3,
        "USAGE_NOT_PERMITTED": 4,
    }
    overall = max(resolved, key=lambda item: severity[item.status]).status
    plain_lines = [r.plain_credit_text for r in resolved if r.plain_credit_text]
    full_lines = [r.full_compliant_credit for r in resolved if r.full_compliant_credit]
    required_links = list(dict.fromkeys(u for r in resolved for u in r.required_links if u))
    required_elements = list(dict.fromkeys(e for r in resolved for e in r.required_elements if e))
    missing_elements = list(dict.fromkeys(m for r in resolved for m in r.missing_elements if m))
    share_alike = any(r.share_alike for r in resolved)
    can_combine_plain = overall in {"ATTRIBUTION_NOT_REQUIRED", "ATTRIBUTION_REQUIRED"}

    if overall == "ATTRIBUTION_NOT_REQUIRED":
        message = (
            "No attribution is legally required under this license. You may optionally paste "
            "the polite credit block below to appreciate the creator."
        )
        copy_text = ""
    elif overall == "ATTRIBUTION_REQUIRED":
        message = "Attribution required under the recorded license. Ready to paste into your post."
        copy_text = "\n\n".join(plain_lines)
    elif overall == "ATTRIBUTION_REQUIRES_LINK":
        message = (
            "Copy the complete credit block below (including the links) into your Instagram, "
            "YouTube, or Facebook description when posting."
        )
        copy_text = "\n\n".join(plain_lines)
    elif overall == "USAGE_NOT_PERMITTED":
        message = "Recorded license does not permit this commercial or modified Reel use."
        copy_text = ""
    else:
        message = "Attribution uncertain or metadata incomplete; review license before posting."
        copy_text = "\n\n".join(plain_lines)

    optional_lines = [
        _format_formal_credit_block(r)
        for r in resolved
        if r.status == "ATTRIBUTION_NOT_REQUIRED"
        and (r.creator or r.source_url or r.source_display)
    ]

    return {
        "status": overall,
        "message": message,
        "credit_text": copy_text,
        "full_compliant_credit": "\n\n".join(full_lines),
        "optional_credit_text": "\n\n".join(optional_lines),
        "can_combine_plain": can_combine_plain,
        "requires_link": overall == "ATTRIBUTION_REQUIRES_LINK",
        "share_alike": share_alike,
        "required_elements": required_elements,
        "required_links": required_links,
        "missing_elements": missing_elements,
        "policy_version": _POLICY_VERSION,
        "assets": [r.to_dict() for r in resolved],
    }


def _resolve_single_asset(
    asset: dict[str, Any],
    *,
    lineage: dict[str, Any],
    modified: bool,
) -> AssetAttribution:
    provider_raw = (
        str(asset.get("provider") or lineage.get("source_provider") or "").strip().casefold()
    )
    source_name = str(asset.get("source_name") or "").strip()
    source_display = source_name or _PROVIDER_DISPLAY.get(
        provider_raw, provider_raw.title() or "Unknown source"
    )
    asset_id = str(asset.get("asset_id") or lineage.get("source_asset_id") or "").strip()
    creator_raw = str(asset.get("creator") or lineage.get("creator") or "").strip()
    creator = "" if creator_raw.casefold() in _GENERIC_CREATORS else creator_raw
    title = str(asset.get("title") or "").strip()
    license_name = str(
        asset.get("license_name") or asset.get("license") or lineage.get("license") or ""
    ).strip()
    license_url = str(asset.get("license_url") or lineage.get("license_url") or "").strip()
    source_url = str(
        asset.get("source_page") or asset.get("source_url") or lineage.get("source_url") or ""
    ).strip()
    lic_low = license_name.casefold()
    mod_status = str(lineage.get("modification_permission_status") or "").casefold()
    is_video = str(asset.get("mode") or asset.get("media_kind") or "").casefold() in {
        "video",
        "moving_footage",
    }
    noun = "Footage" if is_video else "Background photography"

    # 1. Explicit prohibition / non-commercial / no-derivatives / disallowed modification
    if (
        mod_status in {"disallowed", "denied", "not_permitted"}
        or "no derivatives" in lic_low
        or "no-derivatives" in lic_low
        or re.search(r"\bcc[\s-]*by[\s-]*(?:nc|nd)\b", lic_low)
        or "noncommercial" in lic_low
        or "non-commercial" in lic_low
        or "all rights reserved" in lic_low
        or "editorial use only" in lic_low
    ):
        return AssetAttribution(
            status="USAGE_NOT_PERMITTED",
            asset_id=asset_id,
            provider=provider_raw,
            source_display=source_display,
            creator=creator,
            license_name=license_name,
            license_url=license_url,
            source_url=source_url,
            title=title,
            modified=modified,
            plain_credit_text="",
            full_compliant_credit="",
            required_elements=("commercial and derivative rights clearance",),
            message="License terms conflict with commercial or modified social media Reels.",
        )

    # 2. Owner-created assets
    if provider_raw in {"owner", "local_owner", "user_created"} or (
        "owner-created" in lic_low or "owner created" in lic_low
    ):
        return AssetAttribution(
            status="ATTRIBUTION_NOT_REQUIRED",
            asset_id=asset_id,
            provider=provider_raw or "owner",
            source_display="Owner-created",
            creator=creator,
            license_name=license_name or "Owner-created asset",
            license_url=license_url,
            source_url=source_url,
            title=title,
            modified=modified,
            plain_credit_text="",
            full_compliant_credit="",
            message="Owner-created media; no public attribution required.",
        )

    # 3. CC0 / Public Domain / PDM (any provider including Wikimedia/Openverse/NASA/Archive)
    if (
        re.search(r"\bcc0\b|\bpdm\b|public\s+domain|zero\s+rights\s+reserved", lic_low)
        or provider_raw == "nasa"
    ):
        return AssetAttribution(
            status="ATTRIBUTION_NOT_REQUIRED",
            asset_id=asset_id,
            provider=provider_raw,
            source_display=source_display,
            creator=creator,
            license_name=license_name or "Public Domain / CC0",
            license_url=license_url,
            source_url=source_url,
            title=title,
            modified=modified,
            plain_credit_text="",
            full_compliant_credit="",
            message="Public domain / CC0 license; attribution is not required.",
        )

    # 4. Pixabay / Pexels verified official no-attribution-required licenses
    if provider_raw == "pixabay" and ("pixabay" in lic_low or not license_name):
        return AssetAttribution(
            status="ATTRIBUTION_NOT_REQUIRED",
            asset_id=asset_id,
            provider="pixabay",
            source_display="Pixabay",
            creator=creator,
            license_name=license_name or "Pixabay Content License",
            license_url=license_url or "https://pixabay.com/service/license-summary/",
            source_url=source_url,
            title=title,
            modified=modified,
            plain_credit_text="",
            full_compliant_credit="",
            message="Pixabay Content License: attribution is optional (not required).",
        )
    if provider_raw == "pexels" and ("pexels" in lic_low or not license_name):
        return AssetAttribution(
            status="ATTRIBUTION_NOT_REQUIRED",
            asset_id=asset_id,
            provider="pexels",
            source_display="Pexels",
            creator=creator,
            license_name=license_name or "Pexels License",
            license_url=license_url or "https://www.pexels.com/license/",
            source_url=source_url,
            title=title,
            modified=modified,
            plain_credit_text="",
            full_compliant_credit="",
            message="Pexels License: attribution is optional (not required).",
        )

    # 5. Unsplash API strictly requires photographer + Unsplash + UTM referral links
    if provider_raw == "unsplash":
        if not creator:
            return AssetAttribution(
                status="ATTRIBUTION_REVIEW_REQUIRED",
                asset_id=asset_id,
                provider="unsplash",
                source_display="Unsplash",
                creator="",
                license_name=license_name or "Unsplash License",
                license_url=license_url or "https://unsplash.com/license",
                source_url=source_url,
                title=title,
                modified=modified,
                plain_credit_text="",
                full_compliant_credit="",
                missing_elements=("photographer name",),
                message="Unsplash API requires photographer name and referral links.",
            )
        profile_link = (
            f"{source_url}?utm_source=reelstudio&utm_medium=referral"
            if source_url and "utm_source=" not in source_url
            else (source_url or "https://unsplash.com/?utm_source=reelstudio&utm_medium=referral")
        )
        home_link = "https://unsplash.com/?utm_source=reelstudio&utm_medium=referral"
        plain = f"Visuals by {creator} · Unsplash"
        full = _format_formal_credit_lines(
            creator=creator,
            title=title,
            source_display="Unsplash",
            license_name=license_name or "Unsplash License",
            license_url=license_url or "https://unsplash.com/license",
            source_url=profile_link,
            platform_url=home_link,
            modified=modified,
            share_alike=False,
        )
        return AssetAttribution(
            status="ATTRIBUTION_REQUIRES_LINK",
            asset_id=asset_id,
            provider="unsplash",
            source_display="Unsplash",
            creator=creator,
            license_name=license_name or "Unsplash License",
            license_url=license_url or "https://unsplash.com/license",
            source_url=source_url,
            title=title,
            modified=modified,
            plain_credit_text=plain,
            full_compliant_credit=full,
            required_elements=("photographer name", "Unsplash attribution", "UTM referral links"),
            required_links=(profile_link, home_link),
            message="Unsplash API guidelines require photographer & Unsplash referral links.",
        )

    # 6. Coverr API demo tier requires visible app-level link to coverr.co
    if provider_raw == "coverr":
        if "app-level" in lic_low or "demo" in lic_low or not lic_low:
            link = "https://coverr.co"
            plain = "Footage via Coverr" + (f" ({creator})" if creator else "")
            full = _format_formal_credit_lines(
                creator=creator or "Coverr contributor",
                title=title,
                source_display="Coverr",
                license_name=license_name or "Coverr Free API License",
                license_url=license_url or "https://coverr.co/license",
                source_url=source_url or link,
                platform_url=link,
                modified=modified,
                share_alike=False,
            )
            return AssetAttribution(
                status="ATTRIBUTION_REQUIRES_LINK",
                asset_id=asset_id,
                provider="coverr",
                source_display="Coverr",
                creator=creator,
                license_name=license_name or "Coverr Free API License",
                license_url=license_url or "https://coverr.co/license",
                source_url=source_url or link,
                title=title,
                modified=modified,
                plain_credit_text=plain,
                full_compliant_credit=full,
                required_elements=("Coverr attribution link",),
                required_links=(link,),
                message="Coverr Free API tier requires a visible 'Videos by Coverr' link.",
            )
        return AssetAttribution(
            status="ATTRIBUTION_NOT_REQUIRED",
            asset_id=asset_id,
            provider="coverr",
            source_display="Coverr",
            creator=creator,
            license_name=license_name,
            license_url=license_url or "https://coverr.co/license",
            source_url=source_url,
            title=title,
            modified=modified,
            plain_credit_text="",
            full_compliant_credit="",
            message="Coverr License: attribution is not required for this tier.",
        )

    # 7. Creative Commons BY / BY-SA (Wikimedia Commons, Openverse, Archive, etc.)
    cc_match = re.search(r"\bcc[\s-]*by(?:[\s-]*sa)?[\s-]*([234]\.0)?\b", lic_low)
    if cc_match:
        is_sa = "sa" in cc_match.group(0).casefold()
        ver = cc_match.group(1) or "4.0"
        canonical_lic = f"CC BY-SA {ver}" if is_sa else f"CC BY {ver}"
        lic_link = license_url or _CC_LICENSE_URL_MAP.get(
            canonical_lic.casefold(),
            f"https://creativecommons.org/licenses/{'by-sa' if is_sa else 'by'}/{ver}/",
        )
        missing: list[str] = []
        if not creator:
            missing.append("creator/author identity")
        if not source_url:
            missing.append("original source URL")
        if not creator:
            return AssetAttribution(
                status="ATTRIBUTION_REVIEW_REQUIRED",
                asset_id=asset_id,
                provider=provider_raw,
                source_display=source_display,
                creator="",
                license_name=license_name or canonical_lic,
                license_url=lic_link,
                source_url=source_url,
                title=title,
                modified=modified,
                plain_credit_text="",
                full_compliant_credit="",
                required_elements=("creator", "source link", "license link", "changes notice"),
                required_links=(lic_link,),
                missing_elements=tuple(missing),
                share_alike=is_sa,
                message=(
                    f"{canonical_lic} requires creator name, source link, and license link; "
                    "creator metadata is missing."
                ),
            )
        plain = f"{noun} by {creator} · {source_display}"
        if modified:
            plain += ". Edited for this Reel."
        full = _format_formal_credit_lines(
            creator=creator,
            title=title,
            source_display=source_display,
            license_name=canonical_lic,
            license_url=lic_link,
            source_url=source_url,
            platform_url="",
            modified=modified,
            share_alike=is_sa,
        )
        req_elems = ["creator name", "license name & link"]
        if source_url:
            req_elems.append("source link")
        if modified:
            req_elems.append("modification disclosure")
        if is_sa:
            req_elems.append("ShareAlike notice")
        links = tuple(u for u in (source_url, lic_link) if u)
        return AssetAttribution(
            status="ATTRIBUTION_REQUIRES_LINK",
            asset_id=asset_id,
            provider=provider_raw,
            source_display=source_display,
            creator=creator,
            license_name=license_name or canonical_lic,
            license_url=lic_link,
            source_url=source_url,
            title=title,
            modified=modified,
            plain_credit_text=plain,
            full_compliant_credit=full,
            required_elements=tuple(req_elems),
            required_links=links,
            missing_elements=tuple(missing),
            share_alike=is_sa,
            message=(
                f"{canonical_lic} requires a license link"
                + (" and ShareAlike notice" if is_sa else "")
                + (" plus source URL" if source_url else " (source URL missing — verify)")
                + "."
            ),
        )

    # 8. Verified text-only attribution licenses
    if "text credit" in lic_low or "attribution required (text" in lic_low:
        if not creator:
            return AssetAttribution(
                status="ATTRIBUTION_REVIEW_REQUIRED",
                asset_id=asset_id,
                provider=provider_raw,
                source_display=source_display,
                creator="",
                license_name=license_name,
                license_url=license_url,
                source_url=source_url,
                title=title,
                modified=modified,
                plain_credit_text="",
                full_compliant_credit="",
                missing_elements=("creator name",),
                message="Text attribution required, but creator metadata is missing.",
            )
        formal_text = _format_formal_credit_lines(
            creator=creator,
            title=title,
            source_display=source_display,
            license_name=license_name,
            license_url=license_url,
            source_url=source_url,
            platform_url="",
            modified=modified,
            share_alike=False,
        )
        return AssetAttribution(
            status="ATTRIBUTION_REQUIRED",
            asset_id=asset_id,
            provider=provider_raw,
            source_display=source_display,
            creator=creator,
            license_name=license_name,
            license_url=license_url,
            source_url=source_url,
            title=title,
            modified=modified,
            plain_credit_text=formal_text,
            full_compliant_credit=formal_text,
            required_elements=("creator name", "source"),
            message="Text-only attribution satisfies this license.",
        )

    # 9. Missing / unknown / unverified license -> never guess!
    return AssetAttribution(
        status="ATTRIBUTION_REVIEW_REQUIRED",
        asset_id=asset_id,
        provider=provider_raw,
        source_display=source_display,
        creator=creator,
        license_name=license_name or "Unverified / missing license",
        license_url=license_url,
        source_url=source_url,
        title=title,
        modified=modified,
        plain_credit_text="",
        full_compliant_credit="",
        missing_elements=("verified license terms",),
        message="License terms are missing or unverified; review asset before posting.",
    )


def _format_formal_credit_lines(
    *,
    creator: str,
    title: str,
    source_display: str,
    license_name: str,
    license_url: str,
    source_url: str,
    platform_url: str,
    modified: bool,
    share_alike: bool,
) -> str:
    details: list[str] = []
    if creator:
        details.append(f"Creator: {creator}")
    if title:
        details.append(f"Title: {title}")
    if source_display:
        details.append(f"Source: {source_display}")
    if license_name:
        details.append(f"License: {license_name}")
    if source_url:
        details.append(f"Original link: {source_url}")
    if platform_url and platform_url != source_url:
        details.append(f"Platform: {platform_url}")
    if license_url and license_url not in {source_url, platform_url}:
        details.append(f"License link: {license_url}")
    if modified:
        details.append("Note: Visually adapted and edited for this Reel.")
    if share_alike:
        details.append("Terms: ShareAlike applies to adaptations.")
    return f"{_FORMAL_ACK_LINES}\n\n" + "\n".join(details)


def _format_formal_credit_block(attr: AssetAttribution) -> str:
    return _format_formal_credit_lines(
        creator=attr.creator,
        title=attr.title,
        source_display=attr.source_display,
        license_name=attr.license_name,
        license_url=attr.license_url,
        source_url=attr.source_url,
        platform_url="",
        modified=attr.modified,
        share_alike=attr.share_alike,
    )


def _review_summary(message: str) -> dict[str, Any]:
    return {
        "status": "ATTRIBUTION_REVIEW_REQUIRED",
        "message": message,
        "credit_text": "",
        "full_compliant_credit": "",
        "can_combine_plain": False,
        "requires_link": False,
        "share_alike": False,
        "required_elements": [],
        "required_links": [],
        "missing_elements": ["verified license metadata"],
        "policy_version": _POLICY_VERSION,
        "assets": [],
    }
