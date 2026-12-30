"""Deterministic, deliberately modest content integrity checks."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

from reelstudio.creativity.models import CandidateCheck, Language

_DEVANAGARI = re.compile(r"[\u0900-\u097f]")
_LATIN = re.compile(r"[A-Za-z]")
_WORD = re.compile(r"[\w\u0900-\u097f]+", re.UNICODE)
_ROMAN_HINDI_MARKERS = frozenset(
    "aaj ab agar aisa aise apna apne apni aate aaya baat bahut bas bekaar bhai "
    "bhi bol chahiye chhoti chhutti dard dil din dost dosti dono duniya ehsaas "
    "gaya gayi ghar hai hain ho hona hoga hota hoti hum humne intezaar isliye "
    "jaise jaldi jeena kab kabhi kahan kaise kaha kar kare karke karta karti "
    "karte karna karne karoge kaun ki kisi ko kuch kya kyun lekin log mai "
    "mera mere meri mein mujhe nahi nahin pyaar raat raha rahi raho roz sab "
    "saath sach se sukoon socha ta tha thi toh tum tumhara tumhari tumhe tera "
    "tere us usne waqt yaar zindagi zara zaroori par dekh lagta khud jab "
    "sikh leta alag bachane khareedari khol baith jaati jaata yaad achha hoon "
    "sach mein apna apni tumse hum dono thak chup waapis sawal jawaab khabar rishta "
    "aadat bharosa hisaab khushi neend shaam subah aakhri safai ichha mummy papa yaadein "
    "bhool jaana rehna thaate maafi koshish samajh bada chhota pal lamha saans awaaz "
    "chehra muskaan aankh manzil waada safar humsafar sahi bahar baahar andar shant shaant "
    "tufaan toofan lambaa lamba khamoshi padh shabd sakht thaka hua lautenge mitti haath "
    "kholo bikhar shakhs tutne judna chupchaap gehre doobi patti chai seedhiyon "
    "bhaagna bharna mehfooz kona aksar wahi dooriyan laangh paate galat manta fikr "
    "karo ret mutthi tezi fisal ajeeb dukh galti kal saza wala wali bina "
    "bulaye khada mila sunne pata chahta rahe baje pehle baaki guftgu darr jawab "
    "sambhal raat paani bhool lafz ghoom ladna jeb agla hafta jhelenge jaldbaazi "
    "raaste thakaate ghante ghoorte beete guzar pehredaar salah khali bharosa rona "
    "halki ghisi panno bacha shuruat aasaan gehrai toddti aapki doori peeche "
    "bikhra samaan majboori choda safai thakawat aawaz sunte utar khatam hui hue "
    "gaye aati rakha deti dete leti lete teri hote karni aage upar neeche".split()
)
# Cultural loanwords that often appear inside otherwise ENGLISH sentences (e.g. "Making chai at
# 3 PM to procrastinate..."). They must NOT by themselves make an English line pass as Hinglish.
_CULTURAL_BORROWED_WORDS = frozenset(
    "chai roti dal samosa momos masala biryani kurta jugaad desi karma guru dharma "
    "rickshaw chappal paneer paratha lassi maggi pakoda dosa idli".split()
)
# Core Hindi grammar/pronoun/verb/postposition tokens indicating real Hindi sentence structure.
_CORE_HINDI_GRAMMAR = frozenset(
    "hai hain hoon tha thi the mein ko ke ki ka se par aur nahi nahin toh jab tab "
    "kyun kyu kya kaun hum tum woh wo main mera meri mere tera teri tere apna apni "
    "apne tumhara tumhari kar karo karna karni karne karke karta karti karte hota "
    "hoti hote hona hoga hogi lagta lagti lagte hua hui hue gaya gayi gaye raha "
    "rahi rahe rakh rakha jaata jaati jaate aata aati aate mila mili mile de deta "
    "deti dete le leta leti lete mujhe mujhey tumhe unhe isse usse jinhe bina "
    "saath lekin magar bas ab abhi phir fir bhi sirf yaar bahut bohot zyada jyada "
    "thoda thodi kuch koi sab sabko sabhi khud peeche aage upar neeche".split()
)
_ROMAN_HINDI_ALIASES = {
    "acha": "achha",
    "accha": "achha",
    "achha": "achha",
    "bahot": "bahut",
    "bohot": "bahut",
    "bhot": "bahut",
    "he": "hai",
    "hain": "hai",
    "hai": "hai",
    "hun": "hoon",
    "hoon": "hoon",
    "jyada": "zyada",
    "zyada": "zyada",
    "wo": "woh",
    "woh": "woh",
    "krna": "karna",
    "karna": "karna",
    "krke": "karke",
    "karke": "karke",
    "kyu": "kyun",
    "kyun": "kyun",
    "main": "mein",
    "mein": "mein",
    "mai": "mai",
    "me": "mein",
    "muje": "mujhe",
    "mujhe": "mujhe",
    "mujhay": "mujhe",
    "mujhey": "mujhe",
    "nhi": "nahi",
    "nahin": "nahi",
    "nahi": "nahi",
    "pyar": "pyaar",
    "pyaar": "pyaar",
    "rha": "raha",
    "raha": "raha",
    "rhi": "rahi",
    "rahi": "rahi",
    "tho": "toh",
    "toh": "toh",
    "sawal": "sawaal",
    "jawab": "jawaab",
    "choda": "chhoda",
}
_ENGLISH_MIX_CUES = frozenset(
    "actually awkward balance bank but call class coffee confidence daily decide "
    "dinner ever feel friendship friendships full funny group home idea just "
    "best break fail friend friends message movie photo phone permission people plan "
    "planning pose reached reminder schedule remember save simple story text think time "
    "trip trust weekend work a after and are "
    "become because can child else exactly every how last likes more most old "
    "one person place someone start street than was who you speed zone relationship "
    "online sale free delivery shopping shipping charge nobel prize productive screen "
    "weekly report humility shipping charge returns money grocery package meeting "
    "coffee weekend playlist commute boring scary exam plan momos better old photo "
    "instantly wins rest silent phone college instagram reel shared waiting train "
    "some make ordinary afternoon city looked different rain laugh voice note midnight "
    "friend sent before movie started bus arrived office closed stayed early anyway "
    "favorite song change whole evening sunday kitchen quieter found route cab late "
    "least have scene slow reply went straight phase heartbreak convince silent mode "
    "college office placement exam hostel salary rent seen typing silence peace heal "
    "trust effort grow fake loud quiet stay leave promise memory truth alone lonely "
    "closure advice logic feeling character habit forgive miss wait paycheck bills "
    "freedom pov balcony kitchen radio voice notes career calendar fries grocery receipt "
    "rulebook doors tickets pocket future self current test free heavy panic sunday "
    "evening sorry energy vibe stress deadline routine comfort timing healing attachment "
    "boundaries respect expectation regret phase choice change moment chapter space mood "
    "late night ignore art comedy expectations priority priorities feelings overthinking "
    "comfortable seriously reply plans relax race email procrastinate official "
    "room floor diary blanket gym productive party corporate sunday monday exam hall "
    "answer sheet shopping bag hostel terrace syllabus favourite favorite playlist vibe "
    "option screenshots conversation gallery delete notifications mute update schedule "
    "status story typing seen block unfollow toxic closure burnout adulting salary rent "
    "interview placement resume assignment attendance bunk canteen semester library laptop "
    "charger alarm snooze coffee movie series episode traffic metro helmet umbrella "
    "kitchen recipe fridge grocery wallet mirror camera filter caption comment group chat "
    "call video voice audio podcast battery network password google map route ticket "
    "window seat platform airport flight luggage hotel vacation trip budget bill discount "
    "delivery order cancel confirm pending deadline meeting boss manager colleague project "
    "feedback mistake lesson habit control balance normal special simple basic serious "
    "random awkward weird cute calm safe tired busy ready early next same first last real "
    "fake true honest quiet loud silent polite rude hurt miss heal move stay leave wait "
    "forget remember explain understand accept avoid pretend promise trust support comfort "
    "emotion mental health social personal private public future present past decision "
    "doubt fear pride ego drama guilt shame stress relief mind heart soul break fix share "
    "send read write check search find lose win fail try start stop end grow focus dream "
    "goal pause reset effort time life care love bond memories photos friends stories "
    "messages calls texts trips rooms diaries exams habits lessons emails colleagues "
    "notes videos movies songs hours days weeks years lunch break gossip level honestly".split()
)
_RECOGNIZABLE_CLICHE_PATTERNS = (
    re.compile(r"\bpeace\s+(?:was|is|means)\s+(?:an?\s+)?empty\s+room\b", re.I),
    re.compile(r"\bpeople\s+(?:are|were)\s+(?:just\s+)?paths?\s*,?\s+not\s+destinations?\b", re.I),
    re.compile(r"\b(?:kuch\s+)?log\s+raste\s+me\s+milte\s+hai(?:n)?\b.*\bmanzil\b", re.I),
)


def detect_script(text: str) -> str:
    scripts = {unicodedata.name(char, "").split(" ", 1)[0] for char in text if char.isalpha()}
    if not scripts:
        return "other"
    if len(scripts) > 1:
        return "mixed"
    return {"LATIN": "latin", "DEVANAGARI": "devanagari", "ARABIC": "arabic"}.get(
        next(iter(scripts)), "other"
    )


def classify_latin_language(text: str) -> str | None:
    """Classify only supported Latin-script samples; mixed/unsupported scripts stay unknown."""
    if detect_script(text) != "latin":
        return None
    hindi_non_borrowed = _non_borrowed_hindi_tokens(text)
    hindi_core = hindi_non_borrowed & _CORE_HINDI_GRAMMAR
    hindi = len(hindi_non_borrowed)
    english = english_mix_marker_count(text)
    if (hindi >= 2 or len(hindi_core) >= 1) and english >= 1:
        # Avoid classifying an English sentence with one borrowed noun or 'chai' as Hinglish.
        return "Hinglish"
    if hindi >= 2 and english == 0:
        return "Hindi"
    if english >= 2 and hindi == 0:
        return "English"
    if english >= 2 and not hindi_core and hindi <= 1:
        return "English"
    return None


_ENGLISH_HOMOGRAPHS = frozenset({"he", "me", "main", "log", "hum", "par", "ho", "pal"})


def _english_hindi_leak_count(text: str) -> int:
    """Count Roman Hindi markers in English text, ignoring homographs & cultural loanwords."""
    excluded = _ENGLISH_HOMOGRAPHS | _CULTURAL_BORROWED_WORDS
    raw_tokens = {
        token.casefold() for token in _WORD.findall(text) if token.casefold() not in excluded
    }
    aliased = {_ROMAN_HINDI_ALIASES.get(tok, tok) for tok in raw_tokens}
    return len(aliased & (_ROMAN_HINDI_MARKERS - excluded))


def check_candidate(
    text: str,
    language: Language,
    *,
    minimum_words: int | None,
    maximum_words: int | None,
    reference_hashes: set[str],
    requested_language: Language | None = None,
) -> CandidateCheck:
    reasons: list[str] = []
    warnings: list[str] = []
    clean = text.strip()
    words = _WORD.findall(clean)
    script = detect_script(clean)
    if requested_language is not None and language != requested_language:
        reasons.append("requested_language_mismatch")
    if not clean or len(clean) < 2:
        reasons.append("empty_or_too_short")
    if len(clean) > 900:
        reasons.append("excessive_display_length")
    if script != "latin":
        reasons.append("production_text_requires_latin_script")
    hindi_count = roman_hindi_marker_count(clean)
    if language == "Hindi" and hindi_count < 2:
        reasons.append("hindi_expected_roman_hindi")
    if language == "English" and _english_hindi_leak_count(clean):
        reasons.append("english_contains_roman_hindi_markers")
    if language == "Hinglish":
        mixture_issue = hinglish_language_issue(clean)
        if mixture_issue:
            reasons.append(mixture_issue)
            if mixture_issue == "hinglish_language_uncertain":
                warnings.append(
                    "Language evidence is too short or ambiguous for automatic approval."
                )
    if familiar_cliche_issue(clean):
        reasons.append("familiar_social_media_cliche")
    from reelstudio.creativity.quality import detect_cliche_signals

    cliche_warns, _ = detect_cliche_signals(clean)
    warnings.extend(cliche_warns)
    supported_scripts = {"LATIN"}
    if any(
        char.isalpha() and not any(name in unicodedata.name(char, "") for name in supported_scripts)
        for char in clean
    ):
        reasons.append("unsupported_script_character")
    if minimum_words is not None and len(words) < minimum_words:
        warnings.append("below_requested_minimum_words")
    if maximum_words is not None and len(words) > maximum_words:
        warnings.append("above_requested_maximum_words")
    if re.search(r"(?im)^\s*(rationale|explanation|analysis|response)\s*:", clean):
        reasons.append("embedded_explanation_or_schema_label")
    normalized = unicodedata.normalize("NFKC", clean).casefold()
    if hashlib.sha256(normalized.encode()).hexdigest() in reference_hashes:
        reasons.append("exact_local_reference_text_match")
    return CandidateCheck(not reasons, tuple(warnings), tuple(reasons))


def has_roman_hindi_marker(text: str) -> bool:
    """Return whether text contains recognizable Hindi vocabulary in Latin script."""
    return roman_hindi_marker_count(text) > 0


def roman_hindi_marker_count(text: str) -> int:
    tokens = _normalized_hindi_tokens(text)
    return len(tokens & _ROMAN_HINDI_MARKERS)


def english_mix_marker_count(text: str) -> int:
    tokens = {token.casefold() for token in _WORD.findall(text)}
    return len(tokens & _ENGLISH_MIX_CUES)


def _non_borrowed_hindi_tokens(text: str) -> set[str]:
    tokens = _normalized_hindi_tokens(text)
    return (tokens - _CULTURAL_BORROWED_WORDS) & _ROMAN_HINDI_MARKERS


def hinglish_language_issue(text: str) -> str | None:
    """Return a specific mixed-language failure or uncertainty reason, if present.

    Distinguishes:
      - None: genuine Hinglish (real Hindi grammar + meaningful English semantic contribution)
      - 'hinglish_english_only': English sentence with zero Hindi grammar or only borrowed nouns
      - 'hinglish_roman_hindi_only': pure Roman Hindi with no meaningful English mixing
      - 'hinglish_uncertain_single_borrowing': Roman Hindi with only 1 tiny loanword in a long line
      - 'hinglish_language_uncertain': too short/ambiguous to classify reliably
    """
    raw_tokens = [tok.casefold() for tok in _WORD.findall(text)]
    if len(raw_tokens) <= 4:
        return "hinglish_language_uncertain"
    hindi_non_borrowed = _non_borrowed_hindi_tokens(text)
    hindi_core = hindi_non_borrowed & _CORE_HINDI_GRAMMAR
    english_tokens = {tok for tok in raw_tokens if tok in _ENGLISH_MIX_CUES and tok != "pov"}
    if not hindi_non_borrowed and not english_tokens:
        return "hinglish_language_uncertain"
    if not hindi_non_borrowed or (not hindi_core and len(hindi_non_borrowed) < 2):
        return "hinglish_english_only"
    if not english_tokens:
        return "hinglish_roman_hindi_only"
    # Require non-trivial Hindi grammatical presence (at least 18% of words in longer lines).
    if len(raw_tokens) >= 8:
        hindi_hits = sum(
            1
            for tok in raw_tokens
            if _ROMAN_HINDI_ALIASES.get(tok, tok)
            in (_ROMAN_HINDI_MARKERS - _CULTURAL_BORROWED_WORDS)
        )
        if hindi_hits / len(raw_tokens) < 0.18:
            return "hinglish_english_only"
    # In longer lines (>= 14w), a single stray English noun ('party', 'life') is borderline
    # Roman-Hindi-with-borrowing rather than confident code-switching.
    if len(raw_tokens) >= 14 and len(english_tokens) == 1:
        only_tok = next(iter(english_tokens))
        if only_tok in {"party", "life", "time", "plan", "room", "phone", "call", "sorry"}:
            return "hinglish_uncertain_single_borrowing"
    return None


_HINDI_MASCULINE_KI_MISMATCH = re.compile(
    r"\b(?:chai\s+)?ki\s+(?:garam\s+|thanda\s+|purana\s+|naya\s+)?"
    r"(?:cup|phone|mobile|room|plan|bag|laptop|charger|bill|trip|exam|message|text|reply|"
    r"playlist|screenshot|number|time|waqt|din|ghar|dost)\b",
    re.I,
)


def detect_roman_hindi_grammar_hints(text: str) -> list[str]:
    """Detect high-confidence Roman Hindi gender/case mismatches (e.g. 'chai ki garam cup')."""
    hints: list[str] = []
    match = _HINDI_MASCULINE_KI_MISMATCH.search(text)
    if match:
        hints.append(
            f"Possible Hindi gender/case mismatch ('{match.group(0)}'); "
            "masculine noun normally takes 'ka'."
        )
    return hints


def familiar_cliche_issue(text: str) -> str | None:
    """Reject a small explicit set of repeated formulations, not creative quality in general."""
    return (
        "familiar_social_media_cliche"
        if any(pattern.search(text) for pattern in _RECOGNIZABLE_CLICHE_PATTERNS)
        else None
    )


def _normalized_hindi_tokens(text: str) -> set[str]:
    return {
        _ROMAN_HINDI_ALIASES.get(token.casefold(), token.casefold())
        for token in _WORD.findall(text)
    }


def batch_similarity(left: str, right: str) -> float:
    """Token-set Jaccard is a lightweight near-duplicate signal, not semantic similarity."""
    left_tokens = {token.casefold() for token in _WORD.findall(left)}
    right_tokens = {token.casefold() for token in _WORD.findall(right)}
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def load_reference_text_hashes(root: Path) -> set[str]:
    """Hash local visible-text fields for exact-match checks without returning text to callers."""
    path = root / "data" / "references.sqlite3"
    if not path.exists():
        return set()
    hashes: set[str] = set()
    try:
        with sqlite3.connect(path) as db:
            rows = db.execute("SELECT result_json FROM semantic_analyses WHERE status='complete'")
            for (payload,) in rows:
                try:
                    data = json.loads(payload)
                except (TypeError, json.JSONDecodeError):
                    continue
                for observation in data.get("observations", []):
                    if (
                        observation.get("dimension") != "content"
                        or observation.get("attribute") != "visible_text"
                    ):
                        continue
                    value = observation.get("value")
                    texts = value if isinstance(value, list) else [value]
                    for text in texts:
                        if isinstance(text, str) and text.strip():
                            normalized = unicodedata.normalize("NFKC", text.strip()).casefold()
                            hashes.add(hashlib.sha256(normalized.encode()).hexdigest())
    except sqlite3.Error:
        return set()
    return hashes
