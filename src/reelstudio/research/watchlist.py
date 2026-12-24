"""Small private creator watchlist with explicit discovery provenance."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from reelstudio.research.models import utc_now

_HANDLE = re.compile(r"^[A-Za-z0-9._]{1,30}$")

# Starter candidates come from public editorial listings. They remain candidates
# until Business Discovery confirms professional-account access and recent Reels.
STARTER_CANDIDATES: tuple[dict[str, Any], ...] = (
    {
        "username": "dharnaaaaa",
        "provenance_url": "https://www.socialketchup.in/creators/dharna-durga-12165543",
        "provenance_note": (
            "SocialKetchup describes relatable everyday-life comedy; individual Reel themes "
            "remain unverified until caption metadata is retrieved."
        ),
        "languages": ["Hindi", "Hinglish", "English"],
        "categories": ["humor", "everyday_life", "relationships"],
    },
    {
        "username": "shivannitiwari_",
        "provenance_url": "https://www.wizardingmedia.com/case-studies/shivanni-tiwari",
        "provenance_note": (
            "A public agency case study describes recent Roman-Hinglish career and work-life "
            "Reels; source is promotional and account relevance requires API verification."
        ),
        "languages": ["Hinglish"],
        "categories": ["life", "motivation", "work_life", "POV"],
        "uncertainty": "Agency case study; independently verify account access and captions.",
    },
    {
        "username": "mannequin_the_poet",
        "provenance_url": "https://www.financialexpress.com/life/lifestyle/rhymes-to-reels/4332786/",
        "provenance_note": "Financial Express identifies an India-based spoken-word poet.",
        "languages": ["English", "Hindi"],
        "categories": ["poetry", "emotional", "spoken_word"],
    },
    {
        "username": "deeepshiikhaa",
        "provenance_url": "https://www.financialexpress.com/life/lifestyle/rhymes-to-reels/4332786/",
        "provenance_note": "Financial Express identifies a Delhi-based poet and reciter.",
        "languages": ["English", "Hindi"],
        "categories": ["poetry", "emotional", "spoken_word"],
    },
    {
        "username": "evermoreavalon",
        "provenance_url": "https://www.financialexpress.com/life/lifestyle/rhymes-to-reels/4332786/",
        "provenance_note": "Financial Express identifies an India-based poet and creator.",
        "languages": ["English", "Hindi"],
        "categories": ["poetry", "emotional", "spoken_word"],
    },
    {
        "username": "thescriptedshayari",
        "provenance_url": "https://socialveins.com/influencer/instagram/thescriptedshayari",
        "provenance_note": "Socialveins lists the account as Hindi shayari and thoughts.",
        "languages": ["Hindi", "Hinglish"],
        "categories": ["shayari", "emotional", "relationships"],
    },
    {
        "username": "aapkifeelings_",
        "provenance_url": "https://imginn.com/reels/aapkifeelings_/",
        "provenance_note": (
            "A public indexed page identifies Hindi quotes and shayari; source quality is limited."
        ),
        "languages": ["Hindi", "Hinglish"],
        "categories": ["quotes", "shayari", "emotional"],
        "uncertainty": (
            "Third-party index only; verify identity and relevance through the Meta API."
        ),
    },
    {
        "username": "alankar.mishra.1276",
        "provenance_url": "https://theprint.in/opinion/viral-spiral/alankar-mishra-rural-gyani-influencer-shakespeare/2989835/",
        "provenance_note": "ThePrint reports conversational poetry and cultural commentary Reels.",
        "languages": ["Hindi", "English"],
        "categories": ["life", "poetry", "humour", "cultural_commentary"],
    },
)


class CreatorWatchlist:
    def __init__(self, root: Path) -> None:
        self.path = root / "data" / "creator_watchlist.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def list(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            values = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("Local creator watchlist could not be read safely.") from exc
        if not isinstance(values, list):
            raise ValueError("Local creator watchlist must contain a JSON list.")
        entries = [item for item in values if isinstance(item, dict)]
        now = datetime.now(UTC)
        changed = False
        for item in entries:
            expires = item.get("qualification_expires_at")
            if isinstance(expires, str):
                try:
                    if datetime.fromisoformat(expires.replace("Z", "+00:00")) <= now:
                        item["qualification_status"] = "candidate_unverified"
                        item["qualification_expires_at"] = None
                        item["last_page_media_count"] = None
                        item["last_page_relevant_count"] = None
                        changed = True
                except ValueError:
                    item["qualification_status"] = "candidate_unverified"
                    item["qualification_expires_at"] = None
                    changed = True
        if changed:
            self._write(entries)
        return entries

    def seed_candidates(self) -> list[dict[str, Any]]:
        current = {item.get("username", "").casefold(): item for item in self.list()}
        added: list[dict[str, Any]] = []
        for candidate in STARTER_CANDIDATES:
            if candidate["username"].casefold() not in current:
                value = {
                    **candidate,
                    "enabled": True,
                    "qualification_status": "candidate_unverified",
                    "last_successful_retrieval": None,
                    "last_failure_reason": None,
                    "updated_at": utc_now(),
                }
                current[value["username"].casefold()] = value
                added.append(value)
        self._write(list(current.values()))
        return added

    def update(self, username: str, **changes: Any) -> bool:
        if not _HANDLE.fullmatch(username):
            raise ValueError("Instagram username has an invalid format.")
        values = self.list()
        for item in values:
            if item.get("username", "").casefold() == username.casefold():
                item.update(changes, updated_at=utc_now())
                self._write(values)
                return True
        return False

    def add_public_profile_candidate(
        self,
        *,
        username: str,
        provenance_url: str,
        query_category: str,
        query_language: str,
    ) -> bool:
        """Save a direct public profile URL as an unverified lead, never as a qualified creator."""
        if not _HANDLE.fullmatch(username):
            return False
        parsed = urlsplit(provenance_url)
        if (
            parsed.scheme != "https"
            or (parsed.hostname or "").casefold() not in {"instagram.com", "www.instagram.com"}
            or (parsed.path.strip("/").split("/")[:1] or [""])[0].casefold() != username.casefold()
        ):
            return False
        values = self.list()
        if any(str(item.get("username", "")).casefold() == username.casefold() for item in values):
            return False
        values.append(
            {
                "username": username,
                "provenance_url": provenance_url,
                "provenance_note": (
                    "Direct profile URL returned by a public Tavily query. Query-category and "
                    "language labels are discovery hints only; account identity and creative "
                    "suitability remain unverified until manual review and Business Discovery."
                ),
                "query_category_hint": query_category,
                "query_language_hint": query_language,
                "editorial_hints_verified": False,
                "languages": [],
                "categories": [],
                "enabled": True,
                "qualification_status": "candidate_unverified",
                "last_successful_retrieval": None,
                "last_failure_reason": None,
                "updated_at": utc_now(),
            }
        )
        self._write(values)
        return True

    def add_reference_attribution_candidate(
        self,
        *,
        username: str,
        reference_id: str,
        observed_language: str | None = None,
    ) -> bool:
        """Record an explicitly visible reference credit as an unverified account lead."""
        if not _HANDLE.fullmatch(username) or not re.fullmatch(r"ref_[a-f0-9]{64}", reference_id):
            return False
        values = self.list()
        if any(str(item.get("username", "")).casefold() == username.casefold() for item in values):
            return False
        profile_url = f"https://www.instagram.com/{username}/"
        values.append(
            {
                "username": username,
                "profile_url": profile_url,
                "provenance_url": profile_url,
                "provenance_kind": "visible_attribution_in_owner_selected_reference",
                "provenance_note": (
                    "The handle is visibly credited on one local owner-selected reference image. "
                    "The mark may identify an artwork author or reposter; original creator status "
                    "and public profile identity remain unverified."
                ),
                "supporting_reference_ids": [reference_id],
                "identity_status": "visible_attribution_unverified_profile",
                "identity_confidence": "high_for_visible_handle_text",
                "original_creator_status": "unknown",
                "observed_languages": [observed_language] if observed_language else [],
                "languages": [],
                "categories": [],
                "reference_count": 1,
                "creative_suitability_status": "insufficient_single_reference",
                "enabled": True,
                "qualification_status": "candidate_unverified",
                "last_successful_retrieval": None,
                "last_failure_reason": None,
                "updated_at": utc_now(),
            }
        )
        self._write(values)
        return True

    def add_owner_curated_candidates(self, candidates: list[dict[str, str]]) -> int:
        """Add owner-selected Instagram accounts as unverified creative candidates."""
        if not isinstance(candidates, list):
            raise ValueError("Owner-curated candidates must be a list.")
        prepared: list[dict[str, str]] = []
        for item in candidates:
            username = item.get("username", "")
            language = item.get("language", "")
            url = item.get("profile_url", "")
            if not _HANDLE.fullmatch(username):
                raise ValueError("An owner-curated username is invalid.")
            if language not in {"English", "Hindi", "Hinglish"}:
                raise ValueError("Owner-curated language must be English, Hindi or Hinglish.")
            parsed = urlsplit(url)
            if (
                parsed.scheme != "https"
                or (parsed.hostname or "").casefold() not in {"instagram.com", "www.instagram.com"}
                or parsed.path.strip("/").split("/")[0].casefold() != username.casefold()
                or parsed.path.strip("/").split("/")[1:] != ["reels"]
            ):
                raise ValueError(
                    "Owner-curated provenance must be the matching Instagram Reels URL."
                )
            prepared.append({"username": username, "language": language, "profile_url": url})

        values = self.list()
        existing = {str(item.get("username", "")).casefold(): item for item in values}
        changed = 0
        for item in prepared:
            username = item["username"]
            candidate = existing.get(username.casefold())
            if candidate is not None:
                if candidate.get("provenance_kind") == "owner_curated":
                    continue
                candidate["owner_selected"] = True
                candidate["owner_intended_language"] = item["language"]
                candidate["owner_curated_profile_url"] = item["profile_url"]
                candidate["updated_at"] = utc_now()
                changed += 1
                continue
            candidate = {
                "username": username,
                "profile_url": f"https://www.instagram.com/{username}/",
                "provenance_url": item["profile_url"],
                "provenance_kind": "owner_curated",
                "provenance_note": (
                    "The project owner selected this account as a desired creative reference. "
                    "The intended language is an owner preference, not verified account coverage."
                ),
                "owner_selected": True,
                "owner_intended_language": item["language"],
                "editorial_hints_verified": False,
                "languages": [item["language"]],
                "categories": [],
                "identity_status": "owner_curated_username_unverified",
                "identity_confidence": "owner_supplied_profile_url",
                "original_creator_status": "unknown",
                "profile_availability_status": "unverified",
                "historical_creative_suitability_status": "owner_selected_not_evidence_verified",
                "current_creative_suitability_status": "unknown",
                "recent_activity_status": "unknown",
                "creative_suitability_status": "owner_selected_unverified",
                "enabled": True,
                "qualification_status": "candidate_unverified",
                "last_successful_retrieval": None,
                "last_failure_reason": None,
                "updated_at": utc_now(),
            }
            values.append(candidate)
            existing[username.casefold()] = candidate
            changed += 1
        self._write(values)
        return changed

    def import_reference_mappings(self, mappings: list[dict[str, Any]]) -> int:
        """Import owner-reviewed publisher usernames for exact saved Reel references."""
        if not isinstance(mappings, list) or not mappings:
            raise ValueError("The mapping file must contain at least one completed mapping.")
        normalized: list[dict[str, str]] = []
        for item in mappings:
            if not isinstance(item, dict):
                raise ValueError("Each mapping must be a JSON object.")
            reference_id = item.get("reference_id")
            username = item.get("publishing_username")
            shortcode = item.get("shortcode")
            source_url = item.get("original_url")
            language = item.get("language")
            category = item.get("category")
            if not isinstance(reference_id, str) or not re.fullmatch(
                r"ref_[a-f0-9]{64}", reference_id
            ):
                raise ValueError("A mapping has an invalid reference ID.")
            if not isinstance(username, str) or not _HANDLE.fullmatch(username.strip()):
                raise ValueError("A mapping has an invalid Instagram username.")
            if not isinstance(shortcode, str) or not re.fullmatch(
                r"[A-Za-z0-9_-]{5,32}", shortcode
            ):
                raise ValueError("A mapping has an invalid Reel shortcode.")
            expected_url = f"https://www.instagram.com/reel/{shortcode}/"
            if source_url != expected_url:
                raise ValueError("The mapping URL does not match its canonical Reel shortcode.")
            if not isinstance(language, str) or not isinstance(category, str):
                raise ValueError(
                    "A mapping must include the locally observed language and category."
                )
            normalized.append(
                {
                    "reference_id": reference_id,
                    "username": username.strip(),
                    "shortcode": shortcode,
                    "source_url": expected_url,
                    "language": language.strip()[:64],
                    "category": category.strip()[:96],
                }
            )

        grouped: dict[str, list[dict[str, str]]] = {}
        for item in normalized:
            grouped.setdefault(item["username"].casefold(), []).append(item)
        values = self.list()
        by_username = {str(item.get("username", "")).casefold(): item for item in values}
        imported = 0
        for key, records in grouped.items():
            username = records[0]["username"]
            candidate = by_username.get(key)
            if candidate is None:
                candidate = {
                    "username": username,
                    "profile_url": f"https://www.instagram.com/{username}/",
                    "provenance_url": records[0]["source_url"],
                    "enabled": True,
                    "qualification_status": "candidate_unverified",
                    "last_successful_retrieval": None,
                    "last_failure_reason": None,
                    "updated_at": utc_now(),
                }
                values.append(candidate)
                by_username[key] = candidate
            existing_references = {
                str(value) for value in candidate.get("supporting_reference_ids", [])
            }
            for record in records:
                existing_references.add(record["reference_id"])
            mapped = [record for record in normalized if record["username"].casefold() == key]
            prior = candidate.get("reference_link_mappings", [])
            prior_by_id = {
                str(item.get("reference_id")): item
                for item in prior
                if isinstance(item, dict) and item.get("reference_id")
            }
            for record in mapped:
                prior_by_id[record["reference_id"]] = {
                    "reference_id": record["reference_id"],
                    "shortcode": record["shortcode"],
                    "original_url": record["source_url"],
                    "observed_language": record["language"],
                    "observed_category": record["category"],
                    "publisher_identity_source": "owner_reviewed_original_reel_link",
                }
            candidate.update(
                {
                    "provenance_kind": "owner_reviewed_original_reel_link",
                    "provenance_note": (
                        "The project owner manually read this publishing username from one or "
                        "more saved original Reel links. This confirms publisher attribution for "
                        "those selected references only; it does not prove original authorship, "
                        "current activity, account-wide style consistency, or Meta API access."
                    ),
                    "reference_link_mappings": list(prior_by_id.values()),
                    "supporting_reference_ids": sorted(existing_references),
                    "identity_status": "owner_confirmed_publisher_for_reference",
                    "identity_confidence": "owner_reviewed_original_reel_link",
                    "original_creator_status": "unknown",
                    "languages": sorted(
                        {
                            str(record.get("observed_language"))
                            for record in prior_by_id.values()
                            if record.get("observed_language")
                        }
                        | {record["language"] for record in mapped if record["language"]}
                    ),
                    "categories": sorted(
                        {record["category"] for record in mapped if record["category"]}
                        | {
                            str(record.get("observed_category"))
                            for record in prior_by_id.values()
                            if record.get("observed_category")
                        }
                    ),
                    "editorial_hints_verified": False,
                    "reference_count": len(existing_references),
                    "creative_suitability_status": (
                        "historical_multiple_reference_support"
                        if len(existing_references) > 1
                        else "historical_single_reference_support"
                    ),
                    "current_creative_suitability_status": "unknown",
                    "profile_availability_status": "owner_accessible_for_selected_reel",
                    "recent_activity_status": "unknown",
                    "updated_at": utc_now(),
                }
            )
            imported += len(mapped)
        self._write(values)
        return imported

    @staticmethod
    def prioritize_candidates(
        candidates: list[dict[str, Any]], *, limit: int
    ) -> list[dict[str, Any]]:
        """Order existing candidates to cover more editorial tags per bounded pilot.

        Candidate tags are only search/rotation hints. They are never counted as
        evidence that an account publishes the tagged content.
        """
        pool = [item for item in candidates if item.get("enabled", True)]
        category_frequency: dict[str, int] = {}
        language_frequency: dict[str, int] = {}
        for item in pool:
            for category in _string_tags(item.get("categories")):
                category_frequency[category] = category_frequency.get(category, 0) + 1
            for language in _string_tags(item.get("languages")):
                language_frequency[language] = language_frequency.get(language, 0) + 1
        selected: list[dict[str, Any]] = []
        covered_categories: set[str] = set()
        covered_languages: set[str] = set()
        remaining = list(pool)
        while remaining and len(selected) < max(0, limit):

            def score(item: dict[str, Any]) -> tuple[float, int, str]:
                categories = set(_string_tags(item.get("categories")))
                languages = set(_string_tags(item.get("languages")))
                novelty = sum(
                    1 / category_frequency[value]
                    for value in categories - covered_categories
                    if category_frequency.get(value)
                )
                novelty += 0.35 * sum(
                    1 / language_frequency[value]
                    for value in languages - covered_languages
                    if language_frequency.get(value)
                )
                known_relevant = item.get("last_page_relevant_count") or 0
                media_count = item.get("last_page_media_count")
                zero_relevance_penalty = 0.0
                if isinstance(media_count, int) and media_count >= 8 and known_relevant == 0:
                    zero_relevance_penalty = min(1.5, 0.45 + media_count / 16)
                parsed_source = urlsplit(str(item.get("provenance_url", "")))
                path_parts = parsed_source.path.strip("/").split("/")
                direct_profile_lead = (
                    item.get("qualification_status") == "candidate_unverified"
                    and (parsed_source.hostname or "").casefold()
                    in {"instagram.com", "www.instagram.com"}
                    and len(path_parts) == 1
                    and path_parts[0].casefold() == str(item.get("username", "")).casefold()
                )
                direct_lead_priority = 2.0 if direct_profile_lead else 0.0
                recency = item.get("last_successful_retrieval") or ""
                return (
                    novelty
                    + min(float(known_relevant), 5) * 0.08
                    + direct_lead_priority
                    - zero_relevance_penalty,
                    len(categories),
                    str(recency),
                )

            chosen = max(remaining, key=score)
            selected.append(chosen)
            covered_categories.update(_string_tags(chosen.get("categories")))
            covered_languages.update(_string_tags(chosen.get("languages")))
            remaining.remove(chosen)
        return selected

    def _write(self, values: list[dict[str, Any]]) -> None:
        self.path.write_text(
            json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


def _string_tags(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list | tuple):
        return ()
    return tuple(
        sorted(
            {item.strip().casefold() for item in value if isinstance(item, str) and item.strip()}
        )
    )
