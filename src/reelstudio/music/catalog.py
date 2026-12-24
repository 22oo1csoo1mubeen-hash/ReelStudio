"""Allowlisted music catalog metadata retrieval; never fetch previews or artwork."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from reelstudio.music.models import MusicTrack, utc_now


class CatalogError(RuntimeError):
    """A bounded public metadata lookup failed."""


class AppleSearchCatalog:
    """Small Apple Store search adapter restricted to non-promotional metadata fields."""

    endpoint = "https://itunes.apple.com/search"
    provider = "Apple iTunes Search API"

    def search(self, term: str, *, limit: int = 25, country: str = "IN") -> list[MusicTrack]:
        cleaned = " ".join(term.split())
        if not cleaned or len(cleaned) > 100:
            raise ValueError("Search term must contain 1–100 characters.")
        if not 1 <= limit <= 50 or len(country) != 2 or not country.isalpha():
            raise ValueError("Catalog search bounds or country code are invalid.")
        query = urlencode(
            {
                "term": cleaned,
                "country": country.upper(),
                "media": "music",
                "entity": "song",
                "limit": limit,
            }
        )
        request = Request(
            f"{self.endpoint}?{query}",
            headers={"User-Agent": "ReelStudio/0.1 (local music metadata lookup)"},
        )
        try:
            with urlopen(request, timeout=15) as response:
                if response.status != 200:
                    raise CatalogError(f"Apple metadata request returned HTTP {response.status}.")
                try:
                    payload = json.loads(response.read(2_000_001))
                except (ValueError, UnicodeDecodeError) as exc:
                    raise CatalogError(
                        "Apple metadata response was not valid bounded JSON."
                    ) from exc
        except HTTPError as exc:
            raise CatalogError(f"Apple metadata request returned HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise CatalogError(f"Apple metadata lookup failed: {type(exc).__name__}.") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise CatalogError("Apple metadata response had an unsupported structure.")
        received = utc_now()
        output: list[MusicTrack] = []
        for row in payload["results"]:
            if not isinstance(row, dict):
                continue
            track_id = str(row.get("trackId", ""))
            title = str(row.get("trackName", "")).strip()
            artist = str(row.get("artistName", "")).strip()
            source_url = str(row.get("trackViewUrl", "")).split("?", 1)[0]
            if (
                not track_id.isdigit()
                or not title
                or not artist
                or not source_url.startswith("https://music.apple.com/")
            ):
                continue
            output.append(
                MusicTrack(
                    track_id=f"apple-in-{track_id}",
                    title=title[:240],
                    artist=artist[:240],
                    version=(
                        title[title.rfind("(") + 1 : -1]
                        if title.endswith(")")
                        and any(
                            mark in title.casefold()
                            for mark in ("acoustic", "live", "remix", "version")
                        )
                        else ""
                    ),
                    source_provider=self.provider,
                    source_record_id=track_id,
                    source_url=source_url,
                    metadata_retrieved_at=received,
                    store_country=country.upper(),
                    album_title=str(row.get("collectionName", ""))[:240],
                    store_genre=str(row.get("primaryGenreName", ""))[:80] or None,
                )
            )
        return output


def editorially_tag(
    track: MusicTrack,
    *,
    categories: tuple[str, ...],
    moods: tuple[str, ...],
    energy: str,
    tempo: str,
    vocal: str,
    rationale: str,
    confidence: float = 0.68,
) -> MusicTrack:
    """Attach explicit human/editorial suitability, separate from catalog facts."""
    return replace(
        track,
        category_tags=categories,
        mood_tags=moods,
        energy=energy,
        tempo=tempo,
        vocal_preference=vocal,
        editorial_note=rationale,
        editorial_confidence=confidence,
        editorial_source="ReelStudio editorial",
        editorial_reviewed_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )
