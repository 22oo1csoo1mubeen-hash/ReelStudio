"""Contextual visual brief builder for English, Roman Hindi and Hinglish Reel text.

Translates actual everyday meaning into multiple varied, realistic photographic directions
instead of naive category->cliche mappings (not every heartbreak=rain, motivation=mountain).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

_WORD_RE = re.compile(r"[a-zA-Z0-9']+")


@dataclass(frozen=True)
class VisualBrief:
    primary_scene: str
    visual_directions: tuple[str, ...]
    search_queries: tuple[str, ...]
    match_terms: frozenset[str]
    atmosphere: str
    preferred_mood_recipe: str
    basis: str


@dataclass(frozen=True)
class _ConceptRule:
    concept_id: str
    triggers: frozenset[str]
    directions: tuple[str, ...]
    queries: tuple[str, ...]
    match_terms: frozenset[str]
    atmosphere: str
    recipe: str


# Everyday relatable concepts covering English, Roman Hindi and Hinglish phrasing.
_CONCEPT_RULES: tuple[_ConceptRule, ...] = (
    _ConceptRule(
        concept_id="family_home",
        triggers=frozenset(
            {
                "mummy",
                "maa",
                "papa",
                "ghar",
                "home",
                "family",
                "kitchen",
                "rasoi",
                "ammi",
                "baba",
                "mom",
                "dad",
                "parents",
                "dinner",
                "khana",
                "independence",
            }
        ),
        directions=(
            "warm evening home corridor",
            "quiet sunlit kitchen interior",
            "travelling home dusk window",
            "familiar residential lane evening",
        ),
        queries=(
            "quiet evening street lights home",
            "warm kitchen window morning light",
            "india residential lane evening",
            "bus window evening commute home",
            "cozy home hallway warm light",
        ),
        match_terms=frozenset(
            {
                "home",
                "room",
                "kitchen",
                "window",
                "corridor",
                "lane",
                "street",
                "evening",
                "warm",
                "house",
                "family",
            }
        ),
        atmosphere="warm familiar",
        recipe="warm_home",
    ),
    _ConceptRule(
        concept_id="school_college_nostalgia",
        triggers=frozenset(
            {
                "school",
                "college",
                "classroom",
                "class",
                "chhutti",
                "chhuttiyon",
                "chutti",
                "bachpan",
                "childhood",
                "bench",
                "benches",
                "exam",
                "exams",
                "uniform",
                "teacher",
                "hostel",
                "canteen",
                "campus",
                "playground",
                "notebook",
                "bag",
                "weekend",
                "weekends",
            }
        ),
        directions=(
            "empty sunlit classroom desks",
            "school corridor afternoon shadows",
            "old childhood neighbourhood lane",
            "quiet campus walkway trees",
            "open notebook desk sunlight",
        ),
        queries=(
            "empty classroom sunlight desks",
            "school corridor afternoon light",
            "india school playground",
            "open notebook window sunlight",
            "quiet campus pathway trees",
            "old neighborhood street evening",
        ),
        match_terms=frozenset(
            {
                "school",
                "classroom",
                "desk",
                "corridor",
                "campus",
                "college",
                "student",
                "notebook",
                "study",
                "playground",
                "children",
                "education",
                "bench",
                "vintage",
                "street",
                "old",
            }
        ),
        atmosphere="nostalgic warm",
        recipe="nostalgic_analog",
    ),
    _ConceptRule(
        concept_id="morning_phone_silence",
        triggers=frozenset(
            {
                "subah",
                "morning",
                "phone",
                "message",
                "msg",
                "text",
                "notification",
                "call",
                "missed",
                "seen",
                "typing",
                "online",
                "last",
                "wake",
                "alarm",
                "aadat",
                "bed",
                "bedroom",
                "coffee",
                "chai",
            }
        ),
        directions=(
            "early morning bedroom window light",
            "quiet coffee cup morning table",
            "soft curtains sunrise glow",
            "lonely morning street commute",
        ),
        queries=(
            "morning bedroom window sunlight",
            "morning coffee cup window light",
            "quiet early morning street",
            "curtains sunlight bedroom calm",
            "chai tea cup morning table",
        ),
        match_terms=frozenset(
            {
                "morning",
                "bedroom",
                "bed",
                "smartphone",
                "phone",
                "window",
                "curtain",
                "coffee",
                "tea",
                "cup",
                "sunrise",
                "light",
                "room",
                "breakfast",
            }
        ),
        atmosphere="quiet airy",
        recipe="quiet_morning",
    ),
    _ConceptRule(
        concept_id="travel_commute",
        triggers=frozenset(
            {
                "bus",
                "train",
                "metro",
                "safar",
                "journey",
                "travel",
                "station",
                "platform",
                "ticket",
                "window",
                "road",
                "trip",
                "highway",
                "khidki",
                "rasta",
                "raasta",
                "airport",
                "flight",
            }
        ),
        directions=(
            "indian railway station dusk",
            "quiet train window scenery",
            "open highway evening light",
            "empty bus window city",
            "foggy forest mountain road",
        ),
        queries=(
            "indian railway station evening",
            "train window scenic view",
            "quiet highway sunset road",
            "bus window city lights",
            "foggy road forest morning",
            "railway track horizon dusk",
        ),
        match_terms=frozenset(
            {
                "train",
                "railway",
                "station",
                "platform",
                "bus",
                "window",
                "road",
                "highway",
                "travel",
                "journey",
                "track",
                "commute",
                "fog",
                "forest",
                "sky",
            }
        ),
        atmosphere="reflective cinematic",
        recipe="candid_street",
    ),
    _ConceptRule(
        concept_id="rain_night_solitude",
        triggers=frozenset(
            {
                "baarish",
                "barish",
                "rain",
                "monsoon",
                "raat",
                "night",
                "midnight",
                "neend",
                "sadak",
                "street",
                "bheeg",
                "umbrella",
                "chhatri",
                "streetlight",
                "andhera",
                "clouds",
                "badal",
            }
        ),
        directions=(
            "rain drops glass window dusk",
            "empty streetlamp night reflections",
            "quiet wet alley evening",
            "overcast monsoon sky trees",
        ),
        queries=(
            "raindrop glass window night",
            "empty street night lamp rain",
            "wet pavement city reflection",
            "monsoon clouds trees india",
            "umbrella evening street walk",
        ),
        match_terms=frozenset(
            {
                "rain",
                "raindrop",
                "window",
                "glass",
                "wet",
                "street",
                "night",
                "city",
                "lamp",
                "reflection",
                "umbrella",
                "monsoon",
                "clouds",
            }
        ),
        atmosphere="moody atmospheric",
        recipe="late_night_rain",
    ),
    _ConceptRule(
        concept_id="friends_cafe_laughter",
        triggers=frozenset(
            {
                "dost",
                "dosti",
                "yaar",
                "yaari",
                "friend",
                "friends",
                "friendship",
                "cafe",
                "chai",
                "tapri",
                "addaa",
                "adda",
                "laugh",
                "hasi",
                "plan",
                "trip",
                "bunk",
                "gang",
                "group",
                "funny",
                "joke",
                "hasna",
                "pagal",
            }
        ),
        directions=(
            "cozy cafe table warm lighting",
            "friends evening street walk",
            "candid coffee cups sunlight",
            "city terrace dusk hangout",
        ),
        queries=(
            "cozy cafe interior warm lights",
            "coffee cups wooden table sunlight",
            "friends walking evening street",
            "street food tea stall evening",
            "outdoor cafe dusk lights",
        ),
        match_terms=frozenset(
            {
                "friend",
                "friends",
                "people",
                "cafe",
                "coffee",
                "tea",
                "table",
                "walk",
                "street",
                "laughter",
                "warm",
                "together",
                "evening",
            }
        ),
        atmosphere="warm candid",
        recipe="golden_memory",
    ),
    _ConceptRule(
        concept_id="rooftop_sky_dusk",
        triggers=frozenset(
            {
                "chhat",
                "rooftop",
                "terrace",
                "shaam",
                "evening",
                "dusk",
                "sky",
                "aasman",
                "sunset",
                "chaand",
                "moon",
                "stars",
                "taare",
                "breeze",
                "hawa",
                "balcony",
                "khamoshi",
                "silence",
                "peace",
                "sukoon",
            }
        ),
        directions=(
            "quiet rooftop city skyline dusk",
            "balcony overlooking evening lights",
            "pastel twilight clouds horizon",
            "peaceful terrace night sky",
            "birds silhouette sunset sky",
        ),
        queries=(
            "rooftop city lights evening",
            "balcony evening sky calm",
            "twilight pastel clouds horizon",
            "birds silhouette dusk sky",
            "moonlit night sky calm",
            "sunset beach calm sea",
        ),
        match_terms=frozenset(
            {
                "rooftop",
                "balcony",
                "terrace",
                "sky",
                "sunset",
                "dusk",
                "clouds",
                "evening",
                "moon",
                "birds",
                "horizon",
                "cityscape",
                "beach",
                "sea",
            }
        ),
        atmosphere="serene poetic",
        recipe="poetic_dusk",
    ),
    _ConceptRule(
        concept_id="solitary_walk_city",
        triggers=frozenset(
            {
                "walk",
                "walking",
                "akela",
                "akele",
                "alone",
                "tanha",
                "crowd",
                "bheed",
                "shehar",
                "city",
                "life",
                "zindagi",
                "waqt",
                "time",
                "move",
                "change",
                "badal",
                "lesson",
                "grow",
                "growing",
                "adulting",
            }
        ),
        directions=(
            "quiet tree lined walkway dusk",
            "solitary evening park path",
            "blurry city traffic lights twilight",
            "calm riverside path morning",
            "minimal architectural shadows",
        ),
        queries=(
            "quiet park pathway evening light",
            "person walking empty street dusk",
            "riverside morning fog calm",
            "city alley golden hour shadow",
            "autumn leaves pathway peaceful",
        ),
        match_terms=frozenset(
            {
                "walk",
                "walking",
                "path",
                "pathway",
                "park",
                "street",
                "city",
                "alley",
                "tree",
                "autumn",
                "leaves",
                "river",
                "fog",
                "architecture",
                "silhouette",
                "shadow",
            }
        ),
        atmosphere="grounded contemplative",
        recipe="minimal_editorial",
    ),
)

# Diverse fallback pools per category so we NEVER map every Reel in a category to 1 cliche.
_CATEGORY_POOLS: dict[str, tuple[tuple[str, str], ...]] = {
    "heartbreak": (
        ("empty park bench dusk", "late_night_rain"),
        ("lonely hallway evening shadow", "velvet_evening"),
        ("dim cafe table window", "poetic_dusk"),
        ("quiet balcony night city", "late_night_rain"),
        ("train window twilight trees", "nostalgic_analog"),
        ("calm lake mist overcast", "minimal_editorial"),
        ("empty street lamp evening", "velvet_evening"),
    ),
    "romance": (
        ("warm sunlight curtains room", "golden_memory"),
        ("quiet cafe flowers light", "warm_home"),
        ("golden hour pathway trees", "golden_memory"),
        ("city bridge lights dusk", "poetic_dusk"),
        ("sea breeze beach twilight", "poetic_dusk"),
        ("lantern lights evening lane", "warm_home"),
    ),
    "friendship": (
        ("cozy cafe table evening", "golden_memory"),
        ("evening boardwalk warm lights", "candid_street"),
        ("park grass afternoon sunlight", "quiet_morning"),
        ("open road sunset car", "golden_memory"),
        ("street market warm dusk", "candid_street"),
        ("terrace string lights night", "warm_home"),
    ),
    "humor": (
        ("bright coffee desk clutter", "candid_street"),
        ("sleepy cat sunny window", "warm_home"),
        ("colorful urban street daytime", "candid_street"),
        ("morning tea kitchen sunlit", "quiet_morning"),
        ("quirky balcony plants sunlight", "quiet_morning"),
        ("playful dog park grass", "golden_memory"),
    ),
    "nostalgia": (
        ("old neighborhood lane sunset", "nostalgic_analog"),
        ("vintage courtyard sunlight", "nostalgic_analog"),
        ("bicycle leaning old wall", "golden_memory"),
        ("open book window rain", "warm_home"),
        ("dusty attic sunlight beam", "nostalgic_analog"),
        ("indian heritage architecture dusk", "nostalgic_analog"),
    ),
    "motivation": (
        ("early morning empty road", "quiet_morning"),
        ("sunlight through tall trees", "misty_horizon"),
        ("calm ocean dawn horizon", "misty_horizon"),
        ("person walking sunrise trail", "quiet_morning"),
        ("quiet library desk morning", "minimal_editorial"),
        ("city skyline first light", "candid_street"),
    ),
    "shayari": (
        ("candlelight book quiet room", "velvet_evening"),
        ("twilight clouds pastel sky", "poetic_dusk"),
        ("misty river valley dawn", "misty_horizon"),
        ("shadow leaves wall sunset", "nostalgic_analog"),
        ("moonlight water calm ripples", "velvet_evening"),
        ("quiet courtyard evening lamp", "warm_home"),
    ),
    "pov": (
        ("window view moving landscape", "candid_street"),
        ("desk lamp late night study", "velvet_evening"),
        ("balcony view morning city", "quiet_morning"),
        ("empty bookstore aisle calm", "warm_home"),
        ("street crossing twilight light", "candid_street"),
        ("coffee cup rainy glass", "late_night_rain"),
    ),
    "life": (
        ("sunlight wall leaf shadow", "minimal_editorial"),
        ("calm coastal cliffs dusk", "misty_horizon"),
        ("empty pedestrian path autumn", "candid_street"),
        ("quiet bridge fog morning", "misty_horizon"),
        ("warm alley evening lamps", "warm_home"),
        ("wide field wind clouds", "golden_memory"),
    ),
}


def build_visual_brief(
    text: str,
    *,
    category: str = "",
    emotional_tone: str = "",
    seed: str = "",
) -> VisualBrief:
    """Derive varied, meaningful photographic visual directions from the actual text."""
    clean_text = text.strip()
    tokens = {tok.casefold() for tok in _WORD_RE.findall(clean_text)}
    cat = category.strip().casefold()
    tone = emotional_tone.strip().casefold()
    digest = int(hashlib.sha256(f"{seed}|{clean_text}|{cat}|{tone}".encode()).hexdigest()[:8], 16)

    scored: list[tuple[int, _ConceptRule]] = []
    for rule in _CONCEPT_RULES:
        hits = len(tokens & rule.triggers)
        if hits:
            scored.append((hits, rule))
    scored.sort(key=lambda item: (-item[0], item[1].concept_id))

    if scored:
        top_hits, primary = scored[0]
        idx = digest % len(primary.directions)
        chosen_dir = primary.directions[idx]
        directions = list(primary.directions[idx:] + primary.directions[:idx])
        # Rotate query ordering deterministically by seed so repeated runs fetch distinct pages.
        q_start = digest % len(primary.queries)
        queries = list(primary.queries[q_start:] + primary.queries[:q_start])
        match_terms = set(primary.match_terms)
        # Blend secondary matched concept (e.g. school + rain, or morning + phone + travel).
        if len(scored) >= 2:
            secondary = scored[1][1]
            directions.append(secondary.directions[digest % len(secondary.directions)])
            queries.append(secondary.queries[digest % len(secondary.queries)])
            match_terms.update(secondary.match_terms)
        # Also blend one non-cliche category variation.
        cat_pool = _CATEGORY_POOLS.get(cat, _CATEGORY_POOLS["life"])
        extra_q, _ = cat_pool[(digest + 1) % len(cat_pool)]
        if extra_q not in queries:
            queries.append(extra_q)
        return VisualBrief(
            primary_scene=chosen_dir,
            visual_directions=tuple(dict.fromkeys(directions))[:6],
            search_queries=tuple(dict.fromkeys(queries))[:6],
            match_terms=frozenset(match_terms),
            atmosphere=primary.atmosphere,
            preferred_mood_recipe=primary.recipe,
            basis=f"content_concept:{primary.concept_id} (matched {top_hits} cue(s))",
        )

    cat_pool = _CATEGORY_POOLS.get(cat, _CATEGORY_POOLS["life"])
    offset = digest % len(cat_pool)
    rotated = cat_pool[offset:] + cat_pool[:offset]
    directions = tuple(pair[0] for pair in rotated[:4])
    queries = tuple(pair[0] for pair in rotated[:5])
    recipe = rotated[0][1]
    terms = {
        tok.casefold() for phrase in directions for tok in _WORD_RE.findall(phrase) if len(tok) > 2
    }
    if cat:
        terms.add(cat)
    return VisualBrief(
        primary_scene=directions[0],
        visual_directions=directions,
        search_queries=queries,
        match_terms=frozenset(terms),
        atmosphere=tone or "natural cinematic",
        preferred_mood_recipe=recipe,
        basis=f"category_diverse_pool:{cat or 'life'}",
    )
