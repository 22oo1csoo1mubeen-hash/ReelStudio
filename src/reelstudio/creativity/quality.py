"""Honest, technique-sensitive writing quality evaluation (never inflated, never a virality claim).

Fixes the v6 score-saturation problem (where weak fragments scored 90-95) by:
  - Removing automatic brevity bonuses and high constant starting scores.
  - Scrutinizing pseudo-depth patterns (e.g. two-beat '<adj> <noun>. <adj> <noun>.',
    '<abstract> is just <adj> <abstract>.', recycled two-word antitheses, awkward metaphors,
    underdeveloped self-labels, forced single-quoted puns).
  - Evaluating humor, POV, poetry, contrast, confession, wordplay, and reflections with
    technique-appropriate criteria instead of trusting the model's label blindly.
  - Exposing 15 transparent quality dimensions and explicitly marking which dimensions are
    deterministic heuristics versus those requiring AI critic or human judgment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from reelstudio.creativity.techniques import (
    direction_group_for,
    infer_technique_from_text,
    length_bucket_for,
)

_WORD_RE = re.compile(r"[A-Za-z0-9']+")

# Repetitive AI / generic motivational openings (soft warnings, NOT blind bans).
_REPETITIVE_OPENING_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("sometimes_in_life", re.compile(r"^\s*sometimes\s+in\s+life\b", re.I)),
    ("the_truth_is", re.compile(r"^\s*the\s+(?:harsh\s+)?truth\s+is\b", re.I)),
    ("life_teaches_us", re.compile(r"^\s*life\s+teaches\s+us\b", re.I)),
    ("always_remember", re.compile(r"^\s*always\s+remember\b", re.I)),
    ("never_give_up", re.compile(r"^\s*never\s+give\s+up\b", re.I)),
    ("in_a_world_where", re.compile(r"^\s*in\s+a\s+world\s+where\b", re.I)),
    ("at_the_end_of_the_day", re.compile(r"^\s*at\s+the\s+end\s+of\s+the\s+day\b", re.I)),
    ("the_biggest_lesson", re.compile(r"^\s*the\s+biggest\s+lesson\b", re.I)),
    ("real_happiness_is", re.compile(r"^\s*real\s+happiness\s+is\b", re.I)),
    (
        "you_know_youve_grown",
        re.compile(r"^\s*you\s+know\s+you(?:'ve|\s+have)\s+grown\s+when\b", re.I),
    ),
    ("kabhi_kabhi_zindagi", re.compile(r"^\s*kabhi\s+kabhi\s+zindagi\s+(?:mein|me)\b", re.I)),
    ("zindagi_humein_sikhati", re.compile(r"^\s*zindagi\s+hume(?:in)?\s+sikhati\b", re.I)),
    ("hamesha_yaad_rakhna", re.compile(r"^\s*hamesha\s+yaad\s+rakhna\b", re.I)),
)

# Overused syntactic templates (contextual scrutiny).
_OVERUSED_TEMPLATE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "not_x_but_y",
        re.compile(
            r"\bit(?:'s|\s+is)\s+not\s+(?:about\s+)?[^,.!?]{2,36}[,;.]\s+it(?:'s|\s+is)\s+", re.I
        ),
    ),
    (
        "dont_need_x_need_y",
        re.compile(r"\byou\s+(?:don't|do\s+not)\s+need\s+[^,.!?]{2,36}[,;.]\s+you\s+need\s+", re.I),
    ),
    (
        "some_people_others",
        re.compile(r"\bsome\s+people\s+[^,.!?]{3,40}[,;.]\s+(?:while\s+)?others\s+", re.I),
    ),
    (
        "more_you_less_you",
        re.compile(r"\bthe\s+more\s+you\s+[^,.!?]{2,32},\s*the\s+(?:less|more)\s+you\s+", re.I),
    ),
    (
        "used_to_think_now",
        re.compile(r"\bi\s+used\s+to\s+think\s+[^,.!?]{3,40},\s*(?:but\s+)?now\b", re.I),
    ),
    (
        "not_every_x_is_y",
        re.compile(r"^\s*not\s+every\s+\w+(?:\s+\w+)?\s+is\s+(?:a\s+|an\s+|meant\s+)?", re.I),
    ),
    (
        "some_people_are_lessons",
        re.compile(r"^\s*some\s+people\s+are\s+(?:just\s+)?(?:lessons|blessings|chapters)\b", re.I),
    ),
    (
        "lost_myself_finding_you",
        re.compile(r"\bi\s+lost\s+myself\s+(?:trying\s+to\s+|while\s+)?find(?:ing)?\s+you\b", re.I),
    ),
)

_STOCK_CLICHE_PHRASES: tuple[str, ...] = (
    "broken heart",
    "closed doors",
    "open another door",
    "empty room",
    "stars align",
    "rain hides my tears",
    "time heals all",
    "everything happens for a reason",
    "believe in yourself",
    "be yourself",
    "let them go",
    "choose peace",
    "protect your peace",
    "toota hua dil",
    "band darwaze",
    "waqt sab theek",
    "kismat ka khel",
    "sab kuch theek ho jayega",
    "fikr mat karo, sab theek",
    "ret ki tarah",
    "mitti ki tarah",
    "bahar se shant",
    "baahar se sakht",
    "forgiven. not forgotten",
    "forgiven, not forgotten",
    "kachche dhaage",
    "kacche dhaage",
    "ek ganth",
)

# Generic self-help / textbook motivational & recycled social-media quote framing
_GENERIC_MOTIVATION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "trait_is_not_x_it_is_y",
        re.compile(
            r"^\s*(?:confidence|success|happiness|love|peace|strength|courage|maturity|"
            r"discipline)\s+is\s+(?:not|just)\s+",
            re.I,
        ),
    ),
    (
        "recycled_wisdom_opening",
        re.compile(
            r"^\s*(?:people\s+(?:do\s+not|don't)\s+leave\s+because|"
            r"some\s+people\s+arrive\s+just\s+to\s+teach|"
            r"waiting\s+for\s+the\s+right\s+mood|"
            r"the\s+hardest\s+part\s+of\s+(?:getting\s+over|moving\s+on)|"
            r"you\s+can\s+spend\s+years\s+trying\s+to\s+prove)",
            re.I,
        ),
    ),
    (
        "generic_self_help_slogan",
        re.compile(
            r"\b(?:keep\s+going|stay\s+strong|trust\s+the\s+process|good\s+things\s+take\s+time|"
            r"focus\s+on\s+yourself|work\s+in\s+silence)\b",
            re.I,
        ),
    ),
)

# Artificial Hinglish / awkward grafted corporate-or-tech jargon detector
_ARTIFICIAL_HINGLISH_RE = re.compile(
    r"\b(?:silent\s+contrast|personal\s+chat\s+window|emotional\s+notification|"
    r"yaadon\s+ka\s+notification|effortlessly\s+click\s+ho|"
    r"zero\s+reply\s+milna|out\s+of\s+stock\s+ho\s+gay[ae]|"
    r"dhool\s+bhari\s+furniture|reality\s+check\s+na\s+de)\b",
    re.I,
)

# Corny LLM sitcom / listicle phrasing that feels robotic instead of genuinely human.
_LLM_CRINGE_RE = re.compile(
    r"\b(?:ultimate\s+sport|olympic\s+sport|like\s+a\s+security\s+guard|tactical\s+sabotage|"
    r"final\s+boss|unpaid\s+intern|main\s+character\s+energy|core\s+cardio|"
    r"trains?\s+for\s+this\s+in\s+(?:their|his|her)\s+sleep|emotional\s+damage\s+speedrun)\b",
    re.I,
)

# Overcomplicated stretched analogy warning (similes dragging into heavy multi-clause phrasing)
_STRETCHED_ANALOGY_RE = re.compile(
    r"\b(?:is\s+like\s+trying\s+to|are\s+just\s+playing\s+\w+[-\s]\w+|"
    r"aisi\s+lagti\s+hai\s+jaise\b[^.]{30,}|"
    r"aisa\s+hai\s+jaise\b[^.]{30,})",
    re.I,
)

_EXPLANATORY_FILLER: tuple[str, ...] = (
    "basically",
    "in other words",
    "what i mean is",
    "the reason why",
    "as a matter of fact",
    "you need to realize",
    "it is important to",
    "remember that",
    "sabse badi baat ye hai ki",
    "asli sach ye hai ki",
)

_CONTRAST_MARKERS: tuple[str, ...] = (
    "but",
    "yet",
    "while",
    "instead",
    "still",
    "never",
    "par",
    "magar",
    "lekin",
    "phir bhi",
    "nahi",
    "nahin",
    "jabki",
    "baaki",
    "khatam",
)

# Generalizable structural pseudo-depth detectors (NOT exact-sentence blacklists!).
_CONTRAST_ADJ_WORDS = frozenset(
    "silent quiet loud loudest soft softer hard harder broken beautiful empty full "
    "dark bright cold warm heavy light dead alive calm wild sharp dull shallow deep".split()
)
_ABSTRACT_CONCEPT_WORDS = frozenset(
    "clarity grief peace silence wisdom pain truth freedom patience regret healing "
    "closure trust loyalty ego chaos hope fear sorrow joy beauty stillness time "
    "forgiveness maturity growth acceptance destiny fate love anger".split()
)
_HUMAN_ANCHOR_WORDS = frozenset(
    "i you we they he she me my your our their someone people friend friends family "
    "mom dad mother father parents home hostel college office school room phone call "
    "text reply voice name life day night morning evening weekend main hum tum woh wo "
    "mera meri mere tera teri tere dost dosti log ghar raat din subah shaam dil baat "
    "aawaz pyaar rishta mummy papa bhai behen sab kisi".split()
)
_HUMOR_KEYWORDS = frozenset(
    "diabetes comedy meme joke sarcasm broke bank account salary emi fries deadline "
    "alarm snooze fridge wifi laundry dishes grocery".split()
)
_GLOOMY_KEYWORDS = frozenset(
    "grief funeral cry tears trauma alone lonely exhausted heartbreak heartbreak "
    "depressed shattered broken dard aansu rona tanha thaka thakawat".split()
)

# 2-beat adjective+noun fragments: "Silent oceans.\nLoudest waves." / "Quiet rooms. Loud echoes."
_TWO_BEAT_FRAGMENT_RE = re.compile(
    r"^\s*([A-Za-z]+)\s+([A-Za-z]+)\s*[.\n!—-]+\s*([A-Za-z]+)\s+([A-Za-z]+)\s*[.!?…]*\s*$"
)
# Short two-word/three-word antithesis: "Forgiven. Not forgotten." / "Broken. Not beaten."
_SHORT_ANTITHESIS_RE = re.compile(
    r"^\s*([A-Za-z]{4,14})\s*[.,—-]+\s*not\s+([A-Za-z]{4,14})\s*[.!?]*\s*$", re.I
)
# Equation aphorism: "<Abstract> is just <adj> <Abstract>."
_ABSTRACT_EQUATION_RE = re.compile(
    r"^\s*([A-Za-z]+)\s+is\s+(?:just|only|simply)\s+(?:a\s+|an\s+)?(?:[A-Za-z]+\s+)?([A-Za-z]+)\s*[.!?]*\s*$",
    re.I,
)
# Bare self-label confession: "I am <adj> to <verb>."
_BARE_SELF_LABEL_RE = re.compile(
    r"^\s*i(?:'m|\s+am)\s+(?:so\s+|too\s+)?[A-Za-z]{4,16}\s+to\s+[A-Za-z]{3,14}\s*[.!?]*\s*$",
    re.I,
)
# Underdeveloped "Some X become Y." metaphor without context
_BARE_METAPHOR_RE = re.compile(
    r"^\s*some\s+[A-Za-z]+\s+become\s+(?:[A-Za-z]+\s+){1,2}[A-Za-z]+\s*[.!?…]*\s*$",
    re.I,
)

# Which of the 15 dimensions deterministic code can honestly estimate vs require AI/human review.
DETERMINISTIC_DIMENSIONS: frozenset[str] = frozenset(
    {
        "semantic_clarity",
        "logical_coherence",
        "natural_language",
        "originality",
        "category_accuracy",
        "technique_execution",
        "appropriate_brevity",
        "contextual_appropriateness",
        "reading_experience",
    }
)


@dataclass(frozen=True)
class WritingQualityReport:
    score: float  # 0..100 honest heuristic score (NOT a virality or human-acceptance claim)
    length_bucket: str
    word_count: int
    technique: str
    direction_group: str
    signals: dict[str, float]
    dimensions: dict[str, float]
    pseudo_depth_flags: tuple[str, ...] = field(default_factory=tuple)
    category_flags: tuple[str, ...] = field(default_factory=tuple)
    positives: tuple[str, ...] = field(default_factory=tuple)
    warnings: tuple[str, ...] = field(default_factory=tuple)
    negative_flags: tuple[str, ...] = field(default_factory=tuple)
    critic_used: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "score": round(self.score, 2),
            "length_bucket": self.length_bucket,
            "word_count": self.word_count,
            "technique": self.technique,
            "direction_group": self.direction_group,
            "signals": {k: round(v, 3) for k, v in self.signals.items()},
            "dimensions": {k: round(v, 3) for k, v in self.dimensions.items()},
            "pseudo_depth_flags": list(self.pseudo_depth_flags),
            "category_flags": list(self.category_flags),
            "positives": list(self.positives),
            "warnings": list(self.warnings),
            "negative_flags": list(self.negative_flags),
            "critic_used": self.critic_used,
            "disclaimer": (
                "Deterministic heuristics estimate clarity, pattern risk, length fit, and "
                "structural hygiene; emotional resonance, humor payoff, and true originality "
                "require AI critique or human review."
            ),
        }


def detect_cliche_signals(text: str) -> tuple[list[str], list[str]]:
    """Return (warning_codes, negative_flags) for repetitive openings, templates & stock tropes."""
    low = text.strip().casefold()
    warnings: list[str] = []
    flags: list[str] = []
    for code, pat in _REPETITIVE_OPENING_PATTERNS:
        if pat.search(text):
            warnings.append(f"repetitive_opening:{code}")
            flags.append(f"Opens with a familiar quote lead-in ({code.replace('_', ' ')})")
            break
    for code, pat in _OVERUSED_TEMPLATE_PATTERNS:
        if pat.search(text):
            warnings.append(f"overused_structure:{code}")
            flags.append(f"Uses a recycled template ({code.replace('_', ' ')})")
            break
    for phrase in _STOCK_CLICHE_PHRASES:
        if phrase in low:
            warnings.append("stock_imagery_or_slogan")
            flags.append(f"Contains familiar stock phrasing ('{phrase}')")
            break
    return warnings, flags


def detect_pseudo_depth_signals(text: str) -> tuple[list[str], list[str]]:
    """Detect generalizable pseudo-depth / underdeveloped-fragment patterns for scrutiny."""
    clean = text.strip()
    words = [w.casefold() for w in _WORD_RE.findall(clean)]
    warnings: list[str] = []
    flags: list[str] = []

    m_frag = _TWO_BEAT_FRAGMENT_RE.match(clean)
    if m_frag:
        a1, _n1, a2, _n2 = (g.casefold() for g in m_frag.groups())
        if a1 in _CONTRAST_ADJ_WORDS or a2 in _CONTRAST_ADJ_WORDS:
            warnings.append("pseudo_depth:two_beat_adj_noun_fragment")
            flags.append(
                "Contrasting '<adj> <noun>. <adj> <noun>.' fragment lacks clear human insight"
            )
        else:
            warnings.append("fragment_lacks_verb")
            flags.append("Two-beat fragment lacks a clear verb or recognizable human premise")

    if _SHORT_ANTITHESIS_RE.match(clean):
        warnings.append("pseudo_depth:familiar_two_word_antithesis")
        flags.append("Ultra-short 'X. Not Y.' antithesis risks feeling recycled or predictable")

    m_eq = _ABSTRACT_EQUATION_RE.match(clean)
    if m_eq:
        left, right = m_eq.group(1).casefold(), m_eq.group(2).casefold()
        if left in _ABSTRACT_CONCEPT_WORDS and right in _ABSTRACT_CONCEPT_WORDS:
            warnings.append("pseudo_depth:abstract_equation")
            flags.append(
                "Vague '<abstract> is just <abstract>' equation needs clearer human grounding"
            )

    if _BARE_SELF_LABEL_RE.match(clean):
        warnings.append("underdeveloped:bare_self_label")
        flags.append("Vulnerable self-label has limited context or creative distinctiveness")

    if _BARE_METAPHOR_RE.match(clean) and len(words) <= 7:
        warnings.append("underdeveloped:bare_abstract_metaphor")
        flags.append("Short 'Some X become Y' metaphor feels under-explained or awkward")

    # Forced single-quoted emphasis on puns/common words (e.g. 'baad' mein, 'settle' hone).
    quoted_spans = re.findall(r"['‘]([^'’]{2,18})['’]", clean)
    if quoted_spans and len(words) <= 14:
        if any(
            span.casefold() in {"baad", "free", "heavy", "test", "plan", "panic", "saath", "haan"}
            for span in quoted_spans
        ):
            warnings.append("style:forced_quote_pun")
            flags.append("Single quotes highlight a wordplay pivot that may feel forced")

    # Very short lines (<= 5 words) with no human anchor word often read as abstract riddles.
    if len(words) <= 5 and not (set(words) & _HUMAN_ANCHOR_WORDS) and not warnings:
        warnings.append("fragment:missing_human_anchor")
        flags.append("Very short abstract fragment may lack immediate human relatability")

    return warnings, flags


def detect_category_mismatch(text: str, category: str) -> tuple[list[str], list[str]]:
    """Flag obvious surface mismatches between text tone/content and assigned category."""
    cat = category.strip().casefold()
    words = {w.casefold() for w in _WORD_RE.findall(text)}
    warnings: list[str] = []
    flags: list[str] = []
    if cat == "motivation" and (words & _HUMOR_KEYWORDS):
        warnings.append("category_mismatch:joke_in_motivation")
        flags.append("Playful/sarcastic wording appears mismatched with 'motivation' category")
    elif cat == "humor" and (words & _GLOOMY_KEYWORDS) and not (words & _HUMOR_KEYWORDS):
        warnings.append("category_mismatch:gloomy_humor")
        flags.append("Somber emotional wording appears mismatched with 'humor' category")
    return warnings, flags


def evaluate_writing_quality(
    text: str,
    *,
    language: str = "English",
    category: str = "",
    format_label: str = "",
    technique: str = "",
    direction_group: str = "",
    critic_scores: dict[str, float] | None = None,
) -> WritingQualityReport:
    """Compute an honest, un-inflated quality assessment across 15 dimensions."""
    clean = text.strip()
    words = _WORD_RE.findall(clean)
    wc = len(words)
    low_words = {w.casefold() for w in words}
    low = clean.casefold()
    lb = length_bucket_for(clean)
    tech = technique or infer_technique_from_text(
        clean, format_label=format_label, category=category
    )
    grp = direction_group or direction_group_for(tech)

    positives: list[str] = []
    warnings: list[str] = []
    flags: list[str] = []

    cliche_warns, cliche_flags = detect_cliche_signals(clean)
    pseudo_warns, pseudo_flags = detect_pseudo_depth_signals(clean)
    cat_warns, cat_flags = detect_category_mismatch(clean, category)

    # Check additional V8 generic-motivation, stretched-analogy, and Hindi gender signals.
    from reelstudio.creativity.categories import assess_category_consistency
    from reelstudio.creativity.integrity import detect_roman_hindi_grammar_hints

    grammar_hints = (
        detect_roman_hindi_grammar_hints(clean) if language in {"Hindi", "Hinglish"} else []
    )
    cat_check = assess_category_consistency(clean, category)
    if cat_check.mismatch_detected and not cat_warns:
        cat_warns.append(
            f"category_mismatch:{cat_check.declared_category}_to_{cat_check.resolved_category}"
        )
        cat_flags.append(cat_check.reason)
    for code, pat in _GENERIC_MOTIVATION_PATTERNS:
        if pat.search(clean):
            cliche_warns.append(f"generic_motivation:{code}")
            cliche_flags.append("Sounds like generic motivational advice rather than lived insight")
            break
    if _STRETCHED_ANALOGY_RE.search(clean):
        pseudo_warns.append("style:stretched_analogy")
        pseudo_flags.append("Comparison feels stretched or requires extra mental decoding")
    if _ARTIFICIAL_HINGLISH_RE.search(clean):
        pseudo_warns.append("style:artificial_hinglish")
        pseudo_flags.append("Uses unnatural grafted English jargon or forced Hinglish phrasing")
    if _LLM_CRINGE_RE.search(clean):
        pseudo_warns.append("style:llm_cringe")
        pseudo_flags.append("Uses robotic sitcom/meme exaggeration instead of genuine human voice")
    if grammar_hints:
        warnings.append("grammar:hindi_gender_mismatch")
        flags.extend(grammar_hints)

    warnings.extend(cliche_warns + pseudo_warns + cat_warns)
    flags.extend(cliche_flags + pseudo_flags + cat_flags)

    has_human_anchor = bool(low_words & _HUMAN_ANCHOR_WORDS)
    has_contrast = any(re.search(rf"\b{re.escape(m)}\b", low) for m in _CONTRAST_MARKERS)
    has_clause_structure = wc >= 6 and (
        "," in clean or ":" in clean or "—" in clean or has_contrast or has_human_anchor
    )
    filler_hits = sum(1 for f in _EXPLANATORY_FILLER if f in low)

    # --- Base deterministic dimensions (deliberately neutral priors, NOT 0.90-1.0!) ---
    # 1. Semantic clarity
    semantic_clarity = 0.72
    if has_human_anchor:
        semantic_clarity += 0.12
        positives.append("Grounded in recognizable human context")
    if has_clause_structure:
        semantic_clarity += 0.06
    if any("pseudo_depth:" in w or "fragment" in w for w in pseudo_warns):
        semantic_clarity -= 0.34
    elif "style:artificial_hinglish" in pseudo_warns:
        semantic_clarity -= 0.24
    elif any("underdeveloped:" in w for w in pseudo_warns):
        semantic_clarity -= 0.16
    if filler_hits:
        semantic_clarity -= 0.12 * filler_hits
    if len(cliche_warns) >= 2:
        semantic_clarity -= 0.16
    semantic_clarity = _clamp(semantic_clarity)

    # 2. Logical coherence (conservative deterministic proxy; AI critic sharpens this)
    logical_coherence = 0.70
    if has_clause_structure:
        logical_coherence += 0.10
    if any(
        "abstract_equation" in w or "two_beat_adj_noun" in w or "fragment_lacks_verb" in w
        for w in pseudo_warns
    ):
        logical_coherence -= 0.34
    if "style:forced_quote_pun" in pseudo_warns:
        logical_coherence -= 0.10
    logical_coherence = _clamp(logical_coherence)

    # 3. Natural language (conversational rhythm & clean punctuation)
    natural_language = 0.74
    if re.search(r"[!?]{2,}", clean):
        natural_language -= 0.22
        warnings.append("excessive_punctuation")
    if len(re.findall(r"['‘][^'’]{2,18}['’]", clean)) >= 2:
        natural_language -= 0.14
        warnings.append("overused_single_quotes")
    if "style:forced_quote_pun" in pseudo_warns:
        natural_language -= 0.10
    if filler_hits:
        natural_language -= 0.14 * filler_hits
    if grammar_hints:
        natural_language -= 0.22
    if "style:stretched_analogy" in pseudo_warns:
        natural_language -= 0.16
    if "style:artificial_hinglish" in pseudo_warns:
        natural_language -= 0.26
    if "style:llm_cringe" in pseudo_warns:
        natural_language -= 0.24
    natural_language = _clamp(natural_language)

    # 4. Emotional authenticity (neutral deterministic prior; critic/human judge depth!)
    emotional_authenticity = 0.66
    if has_human_anchor:
        emotional_authenticity += 0.10
    if any("pseudo_depth:" in w for w in pseudo_warns):
        emotional_authenticity -= 0.26
    if "style:artificial_hinglish" in pseudo_warns:
        emotional_authenticity -= 0.24
    if "style:llm_cringe" in pseudo_warns:
        emotional_authenticity -= 0.28
    if cliche_warns:
        emotional_authenticity -= 0.18 * len(cliche_warns)
        if any(w.startswith("generic_motivation:") for w in cliche_warns):
            semantic_clarity = _clamp(semantic_clarity - 0.10)
            emotional_authenticity -= 0.08
    emotional_authenticity = _clamp(emotional_authenticity)

    # 5. Originality (local pattern hygiene only — NOT global uniqueness!)
    originality = (
        0.74
        - 0.28 * len(cliche_warns)
        - 0.22
        * sum(
            1
            for w in pseudo_warns
            if "antithesis" in w or "two_beat" in w or "abstract_equation" in w
        )
    )
    if not cliche_warns and not pseudo_warns:
        positives.append("Free of detected cliché openings and pseudo-depth skeletons")
    originality = _clamp(originality)

    # 6. Relatability
    relatability = 0.64 + (0.16 if has_human_anchor else -0.10)
    if grp == "experience" and wc >= 10:
        relatability += 0.08
    if any("pseudo_depth:" in w or "missing_human_anchor" in w for w in pseudo_warns):
        relatability -= 0.20
    relatability = _clamp(relatability)

    # 7. Memorability (conservative heuristic — no free points for brevity!)
    memorability = 0.62
    if has_contrast and has_human_anchor:
        memorability += 0.12
        positives.append("Clear human tension or contrast")
    if 8 <= wc <= 24 and not pseudo_warns and not cliche_warns:
        memorability += 0.08
    if any("pseudo_depth:" in w or "underdeveloped:" in w for w in pseudo_warns):
        memorability -= 0.22
    if any(w.startswith("generic_motivation:") for w in cliche_warns):
        memorability -= 0.14
    memorability = _clamp(memorability)

    # 8. Contextual appropriateness
    contextual_appropriateness = 0.76 - (0.18 if cat_warns else 0.0)
    if wc > 36:
        contextual_appropriateness -= 0.24
        warnings.append("too_long_for_vertical_reel")
        flags.append("Exceeds natural 1-3 line vertical Reel pacing")
    contextual_appropriateness = _clamp(contextual_appropriateness)

    # 9. Category accuracy
    category_accuracy = _clamp(0.76 - 0.36 * len(cat_warns))

    # 10. Technique execution (NO free points just for '\n' or '<=14w' or quotes!)
    technique_execution = 0.66
    if tech in {"pov_scenario", "modern_relatable", "nostalgia_story"}:
        if 10 <= wc <= 34 and has_human_anchor:
            technique_execution += 0.18
            positives.append("Complete relatable scenario with natural detail")
        elif wc < 8:
            technique_execution -= 0.16
    elif tech == "everyday_humor" or category.casefold() == "humor":
        # Humor needs natural setup + turn — NEVER penalize for lacking philosophy!
        if 7 <= wc <= 30 and not cat_warns and not pseudo_warns:
            technique_execution += 0.16
        if cliche_warns:
            technique_execution -= 0.16
    elif tech == "micro_poetry":
        if "\n" in clean and has_human_anchor and not pseudo_warns:
            technique_execution += 0.18
        elif pseudo_warns:
            technique_execution -= 0.28
    elif tech in {"emotional_contrast", "internal_conflict"}:
        if has_contrast and has_human_anchor and not pseudo_warns:
            technique_execution += 0.18
        elif pseudo_warns:
            technique_execution -= 0.28
    elif tech in {"philosophical_oneliner", "uncomfortable_truth"}:
        if has_clause_structure and has_human_anchor and not pseudo_warns:
            technique_execution += 0.16
        elif pseudo_warns or wc < 6:
            technique_execution -= 0.28
    elif tech == "clever_wordplay":
        if "style:forced_quote_pun" in pseudo_warns:
            technique_execution -= 0.22
        elif not pseudo_warns and wc >= 6:
            technique_execution += 0.14
    elif tech == "short_confession":
        if has_human_anchor and wc >= 6 and not pseudo_warns:
            technique_execution += 0.14
        elif "underdeveloped:bare_self_label" in pseudo_warns:
            technique_execution -= 0.22
    else:
        technique_execution += 0.10 if (has_human_anchor and not pseudo_warns) else -0.10
    technique_execution = _clamp(technique_execution)

    # 11. Ending strength (conservative)
    ending_strength = 0.66 + (0.08 if clean.endswith((".", "?", "…")) else 0.0)
    if any("pseudo_depth:" in w for w in pseudo_warns):
        ending_strength -= 0.20
    ending_strength = _clamp(ending_strength)

    # 12. Appropriate brevity (ZERO ultra-short bias! Complete 9-24w & justified 25-35w valued!)
    if 9 <= wc <= 24:
        appropriate_brevity = 0.84
    elif 25 <= wc <= 35:
        appropriate_brevity = 0.78 if grp == "experience" else 0.64
    elif 3 <= wc <= 8:
        # Ultra-short only scores well when free of fragment/pseudo-depth warnings!
        appropriate_brevity = 0.78 if (not pseudo_warns and has_human_anchor) else 0.40
    else:
        appropriate_brevity = 0.36
    appropriate_brevity = _clamp(appropriate_brevity)

    # 13. Meaningful insight (neutral unless humanly grounded; humor not penalized!)
    if tech == "everyday_humor" or category.casefold() == "humor":
        meaningful_insight = 0.70 if not cat_warns and not cliche_warns else 0.48
    else:
        meaningful_insight = 0.62
        if has_human_anchor and has_clause_structure and not pseudo_warns:
            meaningful_insight += 0.14
        if any("pseudo_depth:" in w for w in pseudo_warns):
            meaningful_insight -= 0.30
        if len(cliche_warns) >= 2:
            meaningful_insight -= 0.24
        elif any(w.startswith("generic_motivation:") for w in cliche_warns):
            meaningful_insight -= 0.20
    meaningful_insight = _clamp(meaningful_insight)

    # 14. Structural diversity (set neutrally here; ranking/batch checks lower repeated skeletons!)
    structural_diversity = 0.74 - (
        0.22 if any("two_beat" in w or "antithesis" in w for w in pseudo_warns) else 0.0
    )
    structural_diversity = _clamp(structural_diversity)

    # 15. Reading experience
    reading_experience = _clamp(
        0.35 * natural_language + 0.35 * semantic_clarity + 0.30 * appropriate_brevity
    )

    dimensions = {
        "semantic_clarity": semantic_clarity,
        "logical_coherence": logical_coherence,
        "natural_language": natural_language,
        "emotional_authenticity": emotional_authenticity,
        "originality": originality,
        "relatability": relatability,
        "memorability": memorability,
        "contextual_appropriateness": contextual_appropriateness,
        "category_accuracy": category_accuracy,
        "technique_execution": technique_execution,
        "ending_strength": ending_strength,
        "appropriate_brevity": appropriate_brevity,
        "meaningful_insight": meaningful_insight,
        "structural_diversity": structural_diversity,
        "reading_experience": reading_experience,
    }

    critic_used = False
    if critic_scores:
        critic_used = True
        for dim_key, raw_val in critic_scores.items():
            if dim_key in dimensions:
                norm_val = _clamp(float(raw_val) / 10.0 if raw_val > 1.0 else float(raw_val))
                # Blend AI critic (60%) with deterministic check (40%) on supported dimensions.
                dimensions[dim_key] = _clamp(0.40 * dimensions[dim_key] + 0.60 * norm_val)

    weights = {
        "semantic_clarity": 0.14,
        "logical_coherence": 0.12,
        "natural_language": 0.09,
        "emotional_authenticity": 0.08,
        "originality": 0.09,
        "relatability": 0.08,
        "memorability": 0.05,
        "contextual_appropriateness": 0.04,
        "category_accuracy": 0.06,
        "technique_execution": 0.07,
        "ending_strength": 0.03,
        "appropriate_brevity": 0.04,
        "meaningful_insight": 0.06,
        "structural_diversity": 0.02,
        "reading_experience": 0.03,
    }
    score = 100.0 * sum(dimensions[k] * weights[k] for k in weights)
    # Backward-compatible concise signals dict used by existing ranking/reports.
    # Expose both the legacy 15 keys AND the full 20-dimension V8 editorial map.
    grammatical_correctness = _clamp(
        0.84
        - (0.28 if grammar_hints else 0.0)
        - (0.14 if "excessive_punctuation" in warnings else 0.0)
    )
    language_authenticity = _clamp(natural_language)
    low_explanation_bloat = _clamp(
        0.86 - 0.18 * filler_hits - (0.14 if "style:stretched_analogy" in pseudo_warns else 0.0)
    )
    cliche_safety = _clamp(1.0 - 0.30 * len(cliche_warns))
    anti_forced_depth = _clamp(1.0 - 0.30 * len(pseudo_warns))
    editorial_save_share_appeal = _clamp(
        0.45 * memorability + 0.35 * relatability + 0.20 * emotional_authenticity
    )
    opening_strength = _clamp(
        0.76 - (0.18 if cliche_warns else 0.0) - (0.16 if wc < 5 and not has_human_anchor else 0.0)
    )
    dimensions["immediate_clarity"] = semantic_clarity
    dimensions["grammatical_correctness"] = grammatical_correctness
    dimensions["naturalness"] = natural_language
    dimensions["human_relatability"] = relatability
    dimensions["opening_strength"] = opening_strength
    dimensions["meaningfulness"] = meaningful_insight
    dimensions["logical_consistency"] = logical_coherence
    dimensions["language_authenticity"] = language_authenticity
    dimensions["conciseness_fit"] = appropriate_brevity
    dimensions["low_explanation_bloat"] = low_explanation_bloat
    dimensions["cliche_safety"] = cliche_safety
    dimensions["anti_forced_depth"] = anti_forced_depth
    dimensions["editorial_save_share_appeal"] = editorial_save_share_appeal
    dimensions["concept_novelty"] = originality
    dimensions["reel_format_suitability"] = reading_experience

    signals = {
        "semantic_clarity": dimensions["semantic_clarity"],
        "logical_coherence": dimensions["logical_coherence"],
        "anti_pseudo_depth": anti_forced_depth,
        "anti_cliche": cliche_safety,
        "natural_language": dimensions["natural_language"],
        "grammatical_correctness": grammatical_correctness,
        "technique_execution": dimensions["technique_execution"],
        "category_accuracy": dimensions["category_accuracy"],
        "appropriate_brevity": dimensions["appropriate_brevity"],
    }
    return WritingQualityReport(
        score=max(0.0, min(100.0, score)),
        length_bucket=lb,
        word_count=wc,
        technique=tech,
        direction_group=grp,
        signals=signals,
        dimensions=dimensions,
        pseudo_depth_flags=tuple(dict.fromkeys(pseudo_flags)),
        category_flags=tuple(dict.fromkeys(cat_flags)),
        positives=tuple(dict.fromkeys(positives)),
        warnings=tuple(dict.fromkeys(warnings)),
        negative_flags=tuple(dict.fromkeys(flags)),
        critic_used=critic_used,
    )


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))
