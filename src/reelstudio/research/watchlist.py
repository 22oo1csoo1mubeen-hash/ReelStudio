"""Small private creator watchlist with explicit discovery provenance."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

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

    def _write(self, values: list[dict[str, Any]]) -> None:
        self.path.write_text(
            json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
