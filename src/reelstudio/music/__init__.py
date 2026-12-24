"""Offline-first, evidence-aware music recommendation guidance."""

from reelstudio.music.catalog import AppleSearchCatalog, CatalogError
from reelstudio.music.engine import MusicRecommendationEngine, MusicWeights
from reelstudio.music.models import (
    MusicContext,
    MusicOption,
    MusicRecommendation,
    MusicTrack,
    MusicValidationError,
    OwnerMusicPreferences,
)
from reelstudio.music.store import MusicStore

__all__ = [
    "MusicContext",
    "AppleSearchCatalog",
    "CatalogError",
    "MusicOption",
    "MusicRecommendation",
    "MusicRecommendationEngine",
    "MusicTrack",
    "MusicStore",
    "MusicValidationError",
    "MusicWeights",
    "OwnerMusicPreferences",
]
