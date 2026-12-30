"""Category consistency checks separating presentation format (POV) from subject theme.

In Automatic mode, confident category mismatches can be corrected with traceable evidence before
downstream background/music selection. In Custom mode, categories are NEVER silently rewritten.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_WORD_RE = re.compile(r"[A-Za-z0-9']+")

_FAMILY_SHOPPING_HUMOR = frozenset(
    "mummy mom papa dad shopping bag grocery discount sale bill wifi alarm snooze "
    "blanket gym procrastinate cooking recipe youtube dishes laundry diet".split()
)
_FRIENDSHIP_MARKERS = frozenset(
    "dost dosti yaar friend friends friendship gossip gang hostel roommate classmate".split()
)
_EXHAUSTION_LIFE_MARKERS = frozenset(
    "manane energy taqat thak thakawat exhaustion burnout peace explanations "
    "misunderstand boundaries respect priority priorities self-respect".split()
)
_ROMANCE_MARKERS = frozenset(
    "pyaar pyaar mohabbat ishq crush date dating love romantic tumhara tumhari "
    "partner boyfriend girlfriend kiss hug heart vibe".split()
)
_MOTIVATION_MARKERS = frozenset(
    "confidence discipline consistency win lose failure growth effort habit goal "
    "dream career focus courage patience resilience mehnat himmat koshish manzil".split()
)
_NOSTALGIA_MARKERS = frozenset(
    "bachpan childhood landline cousin summer vacation purana purani purane school "
    "college hostel winter pehli subah playlist gallery photo photos yaad yaadein "
    "memories remember tapri terrace".split()
)
_BROKEN_FRIENDSHIP_PATTERNS = (
    re.compile(r"\bbroken\s+friendship\b", re.I),
    re.compile(r"\bfriends?\s+drift(?:ed|ing)?\s+apart\b", re.I),
    re.compile(r"\bdost(?:i|on)?\b.*\b(?:doori|polite|badal)\b", re.I),
)


@dataclass(frozen=True)
class CategoryAssessment:
    declared_category: str
    resolved_category: str
    mismatch_detected: bool
    auto_corrected: bool
    confidence: str  # "none" | "medium" | "high"
    reason: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "declared_category": self.declared_category,
            "resolved_category": self.resolved_category,
            "mismatch_detected": self.mismatch_detected,
            "auto_corrected": self.auto_corrected,
            "confidence": self.confidence,
            "reason": self.reason,
        }


def assess_category_consistency(
    text: str,
    declared_category: str,
    *,
    is_custom: bool = False,
) -> CategoryAssessment:
    """Assess whether text genuinely matches its declared subject category."""
    declared = (declared_category or "life").strip()
    cat = declared.casefold()
    # Presentation formats ('POV', 'shayari') accept broad themes; validate subject categories.
    if cat in {"pov", "shayari"}:
        return CategoryAssessment(declared, declared, False, False, "none", "")

    words = {w.casefold() for w in _WORD_RE.findall(text)}
    low = text.casefold()
    suggested: str | None = None
    reason = ""
    conf = "none"

    has_friendship = bool(words & _FRIENDSHIP_MARKERS)
    has_romance = bool(words & _ROMANCE_MARKERS)
    has_exhaustion = bool(words & _EXHAUSTION_LIFE_MARKERS)
    has_humor_cue = bool(words & _FAMILY_SHOPPING_HUMOR)
    has_motivation = bool(words & _MOTIVATION_MARKERS)
    has_nostalgia = bool(words & _NOSTALGIA_MARKERS)
    has_broken_friend = any(p.search(low) for p in _BROKEN_FRIENDSHIP_PATTERNS)

    # 1. Hostel/friend talk wrongly tagged romance (no romantic marker present)
    if cat == "romance" and has_friendship and not has_romance:
        suggested = "friendship"
        reason = "Friendship/hostel cues without romantic signals; fits 'friendship' better."
        conf = "high"
    # 2. Pure emotional exhaustion / tired of convincing people wrongly tagged romance
    elif (
        cat == "romance"
        and has_exhaustion
        and not has_romance
        and ("kisi ko" in low or "people" in low or "manane" in low)
    ):
        suggested = "life"
        reason = "General emotional fatigue rather than romantic affection; fits 'life' better."
        conf = "high"
    # 3. Family/shopping/diet everyday joke wrongly tagged motivation
    elif (
        cat == "motivation"
        and has_humor_cue
        and (
            not has_motivation
            or bool(words & {"diet", "shopping", "khana", "food", "mummy", "mom"})
        )
    ):
        suggested = "humor"
        reason = "Everyday playful/household scenario without motivational premise; fits 'humor'."
        conf = "high"
    # 4. Sarcastic/diabetes/comedy joke wrongly tagged motivation
    elif cat == "motivation" and bool(words & {"diabetes", "comedy", "meme", "joke", "sarcasm"}):
        suggested = "humor"
        reason = "Humorous/sarcastic punchline mismatched with 'motivation'."
        conf = "high"
    # 5. Broken friendship / conflict wrongly tagged nostalgia (no memory cues)
    elif (
        cat == "nostalgia"
        and (has_broken_friend or (has_friendship and "fix" in words))
        and not has_nostalgia
    ):
        suggested = "friendship"
        reason = "Friendship conflict rather than a nostalgic memory; fits 'friendship'."
        conf = "high"
    # 6. General self-respect / inner peace reflection wrongly tagged nostalgia
    elif cat == "nostalgia" and has_exhaustion and not has_nostalgia:
        suggested = "life"
        reason = "General life/peace reflection with no memory cues; fits 'life'."
        conf = "medium"
    # 7. Gloomy heartbreak wrongly tagged humor
    elif (
        cat == "humor"
        and bool(
            words & {"grief", "funeral", "cry", "tears", "lonely", "heartbreak", "dard", "aansu"}
        )
        and not has_humor_cue
    ):
        suggested = "heartbreak"
        reason = "Somber emotional wording mismatched with 'humor'."
        conf = "medium"

    if suggested is None:
        return CategoryAssessment(declared, declared, False, False, "none", "")
    # Never silently override explicit Custom mode category!
    if is_custom:
        return CategoryAssessment(declared, declared, True, False, conf, reason)
    auto_fix = conf == "high"
    return CategoryAssessment(
        declared_category=declared,
        resolved_category=suggested if auto_fix else declared,
        mismatch_detected=True,
        auto_corrected=auto_fix,
        confidence=conf,
        reason=reason,
    )


_BREAKUP_CLUSTER_RE = re.compile(
    r"\b(?:breakup|break\s*up|getting\s+over\s+someone|move\s+on|moving\s+on|"
    r"stop\s+checking\s+if\s+they|viewed\s+your\s+story|grieving|ex\b|bhoolna|"
    r"rishtey\s+khatam|silent\s+ignore|zero\s+reply|leave\s+because|ran\s+out\s+of\s+love|"
    r"missing\s+who\s+they\s+were|future\s+you\s+planned|never\s+coming\s+back|"
    r"heartbreak|left\s+me|let\s+go)\b",
    re.I,
)
_DISCOVERY_FRAME_RE = re.compile(
    r"\b(?:find(?:ing|s)?\s+(?:an?|that\s+one)\s+old|"
    r"purani\s+(?:diary|notebook|photo)|purane\s+phone\s+ki\s+gallery|"
    r"scrolling?\s+through\s+old|old\s+grocery\s+receipt)\b",
    re.I,
)


def emotional_cluster(text: str, category: str) -> str:
    """Coarse emotional cluster for pair-level diversity (avoids two breakup Reels together)."""
    cat = (category or "").strip().casefold()
    if _BREAKUP_CLUSTER_RE.search(text) or cat == "heartbreak":
        return "loss_breakup"
    if cat in {"humor", "comedy"}:
        return "humor_light"
    if cat == "nostalgia":
        return "nostalgia_memory"
    if cat == "motivation":
        return "growth_resolve"
    if cat in {"romance", "love"}:
        return "warm_affection"
    if cat == "friendship":
        return "friendship_bond"
    return "life_reflection"


def uses_discovery_frame(text: str) -> bool:
    """Return True if the line opens with the overused 'finding an old X' memory frame."""
    return bool(_DISCOVERY_FRAME_RE.search(text))
