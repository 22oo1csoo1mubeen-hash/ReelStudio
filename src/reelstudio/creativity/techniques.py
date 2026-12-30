"""Balanced two-direction writing taxonomy, flexible lengths, and adaptive diversity planner.

Separates:
  1. SUBJECT CATEGORY (humor, friendship, life, nostalgia, motivation, heartbreak, romance,
     POV, shayari) — preserved cleanly for downstream backgrounds, direction, and music.
  2. CREATIVE DIRECTION GROUP:
       - "experience" (~50% target): POVs, everyday scenarios, nostalgia, humor, conversations
       - "insight"    (~50% target): realizations, psychology, contrast, conflict, metaphors,
                                     confessions, micro-poetry, wordplay, truths, reflections
  3. WRITING TECHNIQUE (14 distinct approaches decoupled from subject category).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Literal

DirectionGroup = Literal["experience", "insight"]


@dataclass(frozen=True)
class WritingTechnique:
    technique_id: str
    label: str
    direction_group: DirectionGroup
    target_share: float
    preferred_lengths: tuple[str, ...]
    craft_hint: str
    punctuation_hint: str
    example_categories: tuple[str, ...]


LENGTH_BUCKETS: dict[str, tuple[int, int, str]] = {
    "ultra_short": (3, 8, "3-8 words ONLY if the complete thought lands clearly without fragments"),
    "short": (9, 15, "9-15 words: crisp, complete, immediately understandable thought"),
    "medium": (16, 24, "16-24 words: natural 1-3 line thought with context and payoff"),
    "longer": (25, 35, "25-35 words: welcome for POVs, conversations, or relatable story payoffs"),
}

# Direction A ("experience") target total: 0.18 + 0.16 + 0.10 + 0.06 = 0.50 (50%)
# Direction B ("insight")    target total: 0.13 + 0.08 + 0.07 + 0.06 + 0.05 + 0.04
#                                         + 0.03 + 0.02 + 0.01 + 0.01 = 0.50 (50%)
TECHNIQUES: tuple[WritingTechnique, ...] = (
    # --- DIRECTION A: EXPERIENCES & RELATABILITY (~50%) ---
    WritingTechnique(
        technique_id="pov_scenario",
        label="POV / relatable scenario",
        direction_group="experience",
        target_share=0.18,
        preferred_lengths=("short", "medium", "longer"),
        craft_hint=(
            "Capture a vivid, immediately recognizable everyday moment, conversation, or social "
            "situation with a clear relatable payoff. Complete sentences are great here. Avoid "
            "recycling old school notebooks or last-bench diaries."
        ),
        punctuation_hint="Optional: 'POV:' opener or natural spoken dialogue.",
        example_categories=("POV", "humor", "friendship", "nostalgia", "romance", "life"),
    ),
    WritingTechnique(
        technique_id="modern_relatable",
        label="Everyday young-adult relatability",
        direction_group="experience",
        target_share=0.16,
        preferred_lengths=("medium", "short", "longer"),
        craft_hint=(
            "Describe real contemporary Indian life — friendships changing, college pressure, "
            "career uncertainty, family interactions, moving away from home, small happy moments, "
            "or money limits. Sound like a real person talking, never a lecture."
        ),
        punctuation_hint="Conversational punctuation; natural commas and clean ending.",
        example_categories=("life", "friendship", "humor", "motivation", "nostalgia", "romance"),
    ),
    WritingTechnique(
        technique_id="nostalgia_story",
        label="Specific memory / nostalgia",
        direction_group="experience",
        target_share=0.10,
        preferred_lengths=("medium", "longer", "short"),
        craft_hint=(
            "Bring back a warm, specific childhood, home, hostel, street, or friendship memory "
            "that makes the reader smile or pause. Stay fresh — skip generic diaries, last "
            "benches, or dusty school notebooks."
        ),
        punctuation_hint="Natural storytelling rhythm; 1-3 readable lines.",
        example_categories=("nostalgia", "friendship", "life", "romance", "POV"),
    ),
    WritingTechnique(
        technique_id="everyday_humor",
        label="Situational humor & banter",
        direction_group="experience",
        target_share=0.06,
        preferred_lengths=("short", "medium", "longer"),
        craft_hint=(
            "Land a genuinely funny observation from a recognizable situation, habit, friend "
            "dynamic, or gentle self-irony. Keep the setup clear and never force absurdity or "
            "explain the joke."
        ),
        punctuation_hint="Clean setup and crisp final turn; minimal punctuation gimmicks.",
        example_categories=("humor", "friendship", "POV", "life", "nostalgia"),
    ),
    # --- DIRECTION B: INSIGHTS & EXPRESSIONS (~50%) ---
    WritingTechnique(
        technique_id="emotional_realization",
        label="Clear emotional realization",
        direction_group="insight",
        target_share=0.13,
        preferred_lengths=("short", "medium", "ultra_short"),
        craft_hint=(
            "Put an honest, universally recognizable feeling into plain everyday words. A complete "
            "thought beats a cryptic fragment — the reader should immediately understand and feel "
            "it on the first read."
        ),
        punctuation_hint="Keep simple; optional soft ellipsis (...) only when hesitation fits.",
        example_categories=("heartbreak", "romance", "life", "friendship", "nostalgia"),
    ),
    WritingTechnique(
        technique_id="human_psychology",
        label="Human behaviour observation",
        direction_group="insight",
        target_share=0.08,
        preferred_lengths=("medium", "short"),
        craft_hint=(
            "Point out a subtle, believable pattern in trust, attachment, effort, priorities, "
            "friendship, or self-respect. Stay grounded and specific — no diagnoses, no sweeping "
            "claims about all people."
        ),
        punctuation_hint="Optional colon (:) only when setting up a concrete example.",
        example_categories=("life", "heartbreak", "friendship", "romance", "motivation"),
    ),
    WritingTechnique(
        technique_id="emotional_contrast",
        label="Meaningful emotional contrast",
        direction_group="insight",
        target_share=0.07,
        preferred_lengths=("short", "medium"),
        craft_hint=(
            "Contrast two clear, connected human truths — appearance vs character, words vs "
            "actions, being wanted vs being needed, polite distance vs real closeness. Never use "
            "empty adjective pairs like 'Silent X. Loud Y.' or cliché 'Forgiven. Not forgotten.'"
        ),
        punctuation_hint="Two balanced clauses or lines with plain, clear wording.",
        example_categories=("life", "heartbreak", "romance", "friendship", "motivation"),
    ),
    WritingTechnique(
        technique_id="internal_conflict",
        label="Internal conflict",
        direction_group="insight",
        target_share=0.06,
        preferred_lengths=("short", "medium", "ultra_short"),
        craft_hint=(
            "Show the honest tug-of-war between logic and feeling — knowing vs accepting, missing "
            "who someone was vs avoiding who they are, wanting closure vs fearing the answer."
        ),
        punctuation_hint="Natural comma or gentle ellipsis (...) only if hesitation is real.",
        example_categories=("heartbreak", "romance", "life", "shayari"),
    ),
    WritingTechnique(
        technique_id="metaphorical_realization",
        label="Grounded metaphor",
        direction_group="insight",
        target_share=0.05,
        preferred_lengths=("short", "medium"),
        craft_hint=(
            "Use ONE clear, everyday physical cause-and-consequence image that illuminates "
            "a human feeling or choice. The reader must immediately see why the image fits — "
            "avoid obscure pairings, random objects, or 'X is just Y' puzzles."
        ),
        punctuation_hint="Clean complete sentence or two balanced lines.",
        example_categories=("romance", "heartbreak", "life", "shayari", "nostalgia"),
    ),
    WritingTechnique(
        technique_id="short_confession",
        label="Honest personal confession",
        direction_group="insight",
        target_share=0.04,
        preferred_lengths=("short", "ultra_short", "medium"),
        craft_hint=(
            "Write a candid, vulnerable admission that feels like a private Notes-app thought "
            "grounded in a real feeling or moment. Avoid bare generic labels with zero context."
        ),
        punctuation_hint="Minimal, natural punctuation.",
        example_categories=("heartbreak", "romance", "nostalgia", "life", "friendship"),
    ),
    WritingTechnique(
        technique_id="micro_poetry",
        label="Accessible micro-poetry / shayari",
        direction_group="insight",
        target_share=0.03,
        preferred_lengths=("short", "medium"),
        craft_hint=(
            "Compose 1-2 flowing, musical lines with clear emotional meaning and natural spoken "
            "rhythm. Never trade meaning for shortness — skip cryptic two-word fragments and "
            "ornate textbook Urdu."
        ),
        punctuation_hint="Use one intentional newline only when rhythm genuinely improves.",
        example_categories=("shayari", "romance", "heartbreak", "nostalgia", "life"),
    ),
    WritingTechnique(
        technique_id="clever_wordplay",
        label="Effortless wordplay",
        direction_group="insight",
        target_share=0.02,
        preferred_lengths=("short", "medium"),
        craft_hint=(
            "Play effortlessly with a single word shifting meaning, or two closely related "
            "Hindi/English words (e.g. understanding vs explaining, time passing vs time kept). "
            "It must make complete logical sense WITHOUT needing single quotes to signal the pun."
        ),
        punctuation_hint="Skip single quotes around the pun unless strictly necessary.",
        example_categories=("life", "romance", "humor", "shayari", "heartbreak"),
    ),
    WritingTechnique(
        technique_id="uncomfortable_truth",
        label="Grounded honest truth",
        direction_group="insight",
        target_share=0.01,
        preferred_lengths=("short", "medium"),
        craft_hint=(
            "Offer a calm, clear reality check that feels recognizable rather than bitter, "
            "preachy, or cynically trying to sound edgy."
        ),
        punctuation_hint="Plain, steady sentence; avoid dramatic dashes.",
        example_categories=("life", "motivation", "friendship", "heartbreak"),
    ),
    WritingTechnique(
        technique_id="philosophical_oneliner",
        label="Clear life reflection",
        direction_group="insight",
        target_share=0.01,
        preferred_lengths=("short", "medium"),
        craft_hint=(
            "State a clear, logically coherent observation about time, effort, growth, or peace "
            "that a friend would understand on the very first read. Never write cryptic riddles "
            "or forced aphorisms."
        ),
        punctuation_hint="Clean complete sentence.",
        example_categories=("life", "motivation", "nostalgia"),
    ),
)

TECHNIQUE_BY_ID: dict[str, WritingTechnique] = {t.technique_id: t for t in TECHNIQUES}

# Subject categories preserved cleanly for downstream direction, backgrounds & music.
SUBJECT_CATEGORIES: tuple[str, ...] = (
    "humor",
    "friendship",
    "life",
    "nostalgia",
    "motivation",
    "heartbreak",
    "romance",
    "POV",
    "shayari",
)

# Maps explicit user Custom format values to compatible writing techniques.
_CUSTOM_FORMAT_MAP: dict[str, tuple[str, str]] = {
    "pov": ("pov_scenario", "short POV expression"),
    "shayari": ("micro_poetry", "concise poetic shayari"),
    "dialogue": ("pov_scenario", "short natural dialogue"),
    "one_liner": ("emotional_realization", "sharp one-line expression"),
    "short_expression": ("short_confession", "short honest expression"),
    "multiline": ("micro_poetry", "compact 2-3 line expression"),
    "observation": ("human_psychology", "human behaviour observation"),
    "question": ("emotional_contrast", "thought-provoking question"),
}

_HUMOR_COMPATIBLE: tuple[str, ...] = (
    "everyday_humor",
    "pov_scenario",
    "modern_relatable",
    "clever_wordplay",
)


def direction_group_for(technique_id: str) -> DirectionGroup:
    """Return 'experience' or 'insight' for a writing technique id."""
    tech = TECHNIQUE_BY_ID.get(technique_id)
    if tech is not None:
        return tech.direction_group
    return (
        "experience"
        if technique_id in {"pov_scenario", "modern_relatable", "nostalgia_story", "everyday_humor"}
        else "insight"
    )


def infer_technique_from_text(text: str, *, format_label: str = "", category: str = "") -> str:
    """Lightweight classification of existing/historical text into a writing technique."""
    low = text.strip().casefold()
    fmt = format_label.casefold()
    cat = category.casefold()
    if low.startswith("pov:") or low.startswith("pov ") or "pov" in fmt:
        return "pov_scenario"
    if "shayari" in cat or "shayari" in fmt or "poet" in fmt or "\n" in text.strip():
        return "micro_poetry"
    if "dialogue" in fmt or ("'" in text and ":" in text) or ('"' in text and ":" in text):
        return "pov_scenario"
    if "humor" in fmt or "humour" in fmt or "joke" in fmt or "banter" in fmt:
        return "everyday_humor"
    if "memory" in fmt or "nostalg" in fmt:
        return "nostalgia_story"
    if "wordplay" in fmt or "pun" in fmt:
        return "clever_wordplay"
    if "confession" in fmt:
        return "short_confession"
    if "metaphor" in fmt:
        return "metaphorical_realization"
    if "psycholog" in fmt or "behaviour" in fmt or "behavior" in fmt:
        return "human_psychology"
    if "uncomfortable" in fmt:
        return "uncomfortable_truth"
    if "contrast" in fmt:
        return "emotional_contrast"
    if "conflict" in fmt:
        return "internal_conflict"
    if "philosoph" in fmt or "reflection" in fmt:
        return "philosophical_oneliner"
    if "humor" in cat or "humour" in cat:
        return "everyday_humor"
    if "relatable" in fmt or "conversational" in fmt or "everyday" in fmt:
        return "modern_relatable"
    if "resolve" in fmt or "motivation" in cat:
        return "philosophical_oneliner"
    if len(low.split()) <= 9:
        return "short_confession"
    return "emotional_realization"


def length_bucket_for(text: str) -> str:
    wc = len(text.split())
    if wc <= 8:
        return "ultra_short"
    if wc <= 15:
        return "short"
    if wc <= 24:
        return "medium"
    return "longer"


def select_adaptive_assignments(
    language: str,
    history: list[dict[str, Any]],
    session_id: str,
    *,
    preferences: dict[str, str] | None = None,
    count: int = 3,
    recent_window: int = 48,
    experience_target_share: float = 0.50,
) -> tuple[dict[str, str], ...]:
    """Select balanced category × direction_group × technique × length assignments.

    - In Automatic mode: balances Direction A ("experience", ~50%) and Direction B ("insight",
      ~50%) over recent history without rigid alternation, keeps categories rotating fairly,
      and allows natural complete lengths without ultra-short bias.
    - In Custom mode: strictly honors explicit user category / format / tone choices.
    """
    prefs = preferences or {}
    recent = history[-recent_window:]
    cat_counts: dict[str, int] = {}
    tech_counts: dict[str, int] = {}
    group_counts: dict[str, int] = {"experience": 0, "insight": 0}
    for row in recent:
        c = str(row.get("primary_category") or "").casefold()
        if c:
            cat_counts[c] = cat_counts.get(c, 0) + 1
        t = str(row.get("writing_technique") or "").casefold()
        if not t:
            t = infer_technique_from_text(
                str(row.get("display_text") or ""),
                format_label=str(row.get("format") or ""),
                category=c,
            )
        tech_counts[t] = tech_counts.get(t, 0) + 1
        grp = str(row.get("direction_group") or direction_group_for(t))
        if grp in group_counts:
            group_counts[grp] += 1

    total_recent = max(1, len(recent))
    seed_int = int(hashlib.sha256(f"{session_id}:{language}".encode()).hexdigest()[:8], 16)

    # Rotate categories deterministically and prioritize under-represented ones.
    cat_offset = seed_int % len(SUBJECT_CATEGORIES)
    cat_rotated = SUBJECT_CATEGORIES[cat_offset:] + SUBJECT_CATEGORIES[:cat_offset]
    cat_order = sorted(cat_rotated, key=lambda c: cat_counts.get(c.casefold(), 0))

    # Decide target direction-group sequence for this batch so 2-3 Reel runs naturally mix
    # BOTH Experience and Insight while correcting historical drift toward 50/50.
    exp_share = group_counts["experience"] / total_recent
    planned_groups: list[DirectionGroup] = []
    sim_exp = group_counts["experience"]
    sim_ins = group_counts["insight"]
    for i in range(count):
        sim_total = max(1, sim_exp + sim_ins)
        if i == 0 and recent:
            pick: DirectionGroup = (
                "experience" if exp_share < experience_target_share else "insight"
            )
        elif sim_exp / sim_total < experience_target_share - 0.02:
            pick = "experience"
        elif sim_exp / sim_total > experience_target_share + 0.02:
            pick = "insight"
        else:
            pick = "experience" if (seed_int + i) % 2 == 0 else "insight"
        planned_groups.append(pick)
        if pick == "experience":
            sim_exp += 1
        else:
            sim_ins += 1

    tech_offset = (seed_int // 7) % len(TECHNIQUES)
    tech_rotated = TECHNIQUES[tech_offset:] + TECHNIQUES[:tech_offset]
    tech_order = sorted(
        tech_rotated,
        key=lambda t: (tech_counts.get(t.technique_id, 0) / total_recent) - t.target_share,
    )

    slots: list[dict[str, str]] = []
    used_cats: set[str] = set()
    used_techs: set[str] = set()
    explicit_cat = prefs.get("category")
    explicit_fmt = prefs.get("format")
    explicit_tone = prefs.get("tone")

    for idx in range(count):
        desired_group = planned_groups[idx]
        if explicit_cat:
            category = explicit_cat
        else:
            # Never starve an under-represented category (e.g. 'shayari' at 0 uses vs others >= 2).
            least_cat = next((c for c in cat_order if c not in used_cats), None)
            min_used = cat_counts.get(least_cat.casefold(), 0) if least_cat else 0
            # Prefer a category naturally compatible with the desired direction group unless another
            # category is clearly starved (trailing by >= 2 uses).
            group_cats = (
                ("POV", "humor", "nostalgia", "friendship", "life", "romance")
                if desired_group == "experience"
                else (
                    "heartbreak",
                    "romance",
                    "life",
                    "friendship",
                    "shayari",
                    "motivation",
                    "nostalgia",
                )
            )
            group_pick = next(
                (c for c in cat_order if c not in used_cats and c in group_cats), None
            )
            if least_cat and (
                group_pick is None or cat_counts.get(group_pick.casefold(), 0) >= min_used + 2
            ):
                category = least_cat
            else:
                category = group_pick or cat_order[idx % len(cat_order)]
            used_cats.add(category)

        if explicit_fmt:
            mapped_tech_id, fmt_label = _CUSTOM_FORMAT_MAP.get(
                explicit_fmt.casefold(), ("emotional_realization", explicit_fmt.replace("_", " "))
            )
            tech = TECHNIQUE_BY_ID.get(mapped_tech_id, TECHNIQUES[0])
        elif category.casefold() == "pov":
            tech = TECHNIQUE_BY_ID["pov_scenario"]
            fmt_label = "short POV expression"
        elif category.casefold() == "shayari":
            tech = TECHNIQUE_BY_ID["micro_poetry"]
            fmt_label = "concise poetic shayari"
        elif category.casefold() == "humor":
            tech = next(
                (
                    t
                    for t in tech_order
                    if t.technique_id not in used_techs and t.technique_id in _HUMOR_COMPATIBLE
                ),
                TECHNIQUE_BY_ID["everyday_humor"],
            )
            fmt_label = tech.label.lower()
        else:
            # First match desired direction group + unused + compatible category.
            tech = next(
                (
                    t
                    for t in tech_order
                    if t.direction_group == desired_group
                    and t.technique_id not in used_techs
                    and category in t.example_categories
                ),
                next(
                    (
                        t
                        for t in tech_order
                        if t.direction_group == desired_group and t.technique_id not in used_techs
                    ),
                    next(
                        (
                            t
                            for t in tech_order
                            if t.technique_id not in used_techs and category in t.example_categories
                        ),
                        tech_order[idx % len(tech_order)],
                    ),
                ),
            )
            fmt_label = tech.label.lower()
        used_techs.add(tech.technique_id)

        # Pick a natural length bucket preferred by this technique (no forced ultra-short bias!).
        len_choices = tech.preferred_lengths
        preferred_lb = len_choices[(seed_int + idx) % len(len_choices)]
        lb_min, lb_max, lb_desc = LENGTH_BUCKETS[preferred_lb]

        lang_note = ""
        if language == "Hindi":
            lang_note = (
                " Write the ENTIRE line in natural spoken Roman Hindi (never switch to English)."
            )
        elif language == "English" and category.casefold() == "shayari":
            lang_note = " Write poetic lines in 100% ENGLISH ONLY (ZERO Hindi or Urdu words)."
        elif language == "Hinglish":
            lang_note = (
                " Use real conversational Hinglish: Hindi sentence structure/verbs with at least "
                "2 natural everyday English content words (never pure Hindi, even for shayari or "
                "contrast, and never English with just one Hindi noun)."
            )
        if category.casefold() == "humor":
            lang_note += (
                " Make it genuinely relatable and lightly funny — not gloomy or forced absurdity."
            )
        elif category.casefold() == "motivation":
            lang_note += " Keep it genuinely encouraging or grounded — not a sarcastic joke."

        dir_label = (
            "Experience & relatability"
            if tech.direction_group == "experience"
            else "Insight & expression"
        )
        slot: dict[str, str] = {
            "category": category,
            "format": fmt_label,
            "writing_technique": tech.technique_id,
            "direction_group": tech.direction_group,
            "length_target": preferred_lb,
            "direction": (
                f"Direction: {dir_label}. "
                f"Technique: {tech.label}. {tech.craft_hint} "
                f"Natural length guide: {lb_desc} ({lb_min}-{lb_max}w). "
                f"{tech.punctuation_hint}{lang_note}"
            ),
        }
        if explicit_tone:
            slot["emotional_tone"] = explicit_tone
        slots.append(slot)
    return tuple(slots)
