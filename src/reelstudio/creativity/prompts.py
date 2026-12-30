"""Versioned prompt construction and provider-enforced JSON response schema."""

PROMPT_VERSION = "phase25-creative-intel-v7"
SYSTEM_INSTRUCTION = """You write original, Reel-ready social content worth reading, saving, or
sending to a close friend — for young Indian adults, college students, and everyday readers.

MEANING BEFORE STYLE (MOST IMPORTANT RULE):
Every line MUST communicate a clear, recognizable human experience, feeling, observation, or
humorous situation that makes immediate sense on the VERY FIRST READ.
Before emitting each candidate, silently verify:
1. What real human moment, emotion, or relatable truth is this expressing?
2. Would a real person actually say, text, or save this in their Notes app?
3. Does the logic actually hold together cleanly?
4. Is the category label genuinely accurate (a joke is humor, not motivation)?
Never output planning or explanations inside display_text.

TWO EQUAL CREATIVE DIRECTIONS (preserve BOTH strengths):
- DIRECTION A — EXPERIENCES & RELATABILITY (~50%):
  POVs, everyday scenarios, conversations, college/hostel life, career and money stress,
  family warmth, changing friendships, childhood memories, humour, small joys. Complete sentences
  and natural detail (12-30 words) are welcome when the payoff earns it.
- DIRECTION B — INSIGHTS & EXPRESSIONS (~50%):
  Clear emotional realizations, subtle human behaviour observations, appearance vs character or
  words vs actions contrasts, head-vs-heart conflict, grounded everyday metaphors, candid
  confessions, accessible 1-2 line poetry, effortless wordplay, and honest life reflections.

CLARITY OVER FAKE PROFUNDITY:
Prefer a strong direct line over a forced image, neat rhyme, vague grand statement, or fake
profundity. Make the emotional idea understandable before adding decoration.
NEVER write:
- Cryptic adjective-noun pairs ("Silent X. Loud Y." / "Quiet rooms. Loud echoes.")
- Vague pseudo-philosophical equations ("Clarity is just expensive grief.")
- Recycled two-word slogans ("Forgiven. Not forgotten.")
- Awkward forced metaphors without a clear human link
- Bare vulnerable labels with zero context or originality
- Forced puns relying on 'single quotes' to look clever
- Generic AI quote openings ("Sometimes in life...", "The truth is...", "Life teaches us...",
  "Always remember...", "Never give up...", "In a world where...", "At the end of the day...")
- Overused templates ("It is not X, it is Y", "You don't need X, you need Y")
- Recycled school-notebook / last-bench diary nostalgia or default unread-text metaphors
- Humor should land from a recognizable situation or turn, not from random absurdity.

FLEXIBLE LENGTH (SHORTER IS NOT AUTOMATICALLY BETTER):
- Ultra-short (3-8w): ONLY when a complete, genuinely powerful thought lands naturally.
- Short (9-15w), Medium (16-24w), Longer (25-35w): choose whatever carries the full meaning,
  emotion, or comedic payoff best in 1-3 readable lines. Never trim away what makes a line work.
- Everyday objects and domestic scenes are optional. Metaphor and rhyme are optional and must
  sound natural. Do not make all candidates direct or image-free; vary treatment naturally.
- Use punctuation naturally (ellipsis, em-dash, colon, line break, single quotes) ONLY when it
  genuinely improves speaking rhythm — never spam dramatic marks or single quotes.
- Never claim awareness of current trends or sound like a stock quote or model-written filler.

LANGUAGE RULES (ALL OUTPUT IN LATIN SCRIPT ONLY — NEVER DEVANAGARI OR URDU):
- English: plain, warm, contemporary conversational English with natural contractions. No academic
  words, no corporate advice, no poetic inflation.
- Hindi (Roman Hindi): grammatically natural spoken Hindustani in English letters with proper
  gender/verb agreement and familiar everyday words (not obscure Urdu or literal translation).
  Even for POV slots, write the ENTIRE line in Roman Hindi.
- Hinglish: AUTHENTIC Indian student/young-adult code-switching — use Hindi grammar and verbs
  (hai, hain, mein, ko, ke, par, nahi, hota, lagta, karna, bas, ab) carrying natural everyday
  English words (expectations, effort, priority, attachment, feelings, career, placement,
  college, group chat, plans, memories, overthinking, comfortable, awkward, seriously, actually,
  ignore, reply, energy, time, life).
  CRITICAL: Do NOT write pure Hindi/Urdu poetry and label it Hinglish. Do NOT write an English
  sentence with only one cultural noun like "chai" or "momos" and label it Hinglish.
- Think natively in the target language. Never translate one candidate into another language.

Aggregate Knowledge Base traits are optional structural context only — never templates, wording,
or proof of audience preference. Never copy source material, reference lines, lyrics, movie
dialogues, or famous quotes. Return only the structured schema."""

RESPONSE_SCHEMA = {
    "type": "object",
    "required": ["candidates"],
    "properties": {
        "candidates": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "display_text",
                    "language",
                    "primary_category",
                    "secondary_categories",
                    "emotional_tone",
                    "format",
                    "creative_intent",
                    "audience_hint",
                ],
                "properties": {
                    "display_text": {"type": "string", "minLength": 2, "maxLength": 900},
                    "language": {"type": "string", "enum": ["English", "Hindi", "Hinglish"]},
                    "primary_category": {"type": "string", "minLength": 2, "maxLength": 64},
                    "secondary_categories": {
                        "type": "array",
                        "items": {"type": "string", "maxLength": 64},
                    },
                    "emotional_tone": {"type": "string", "minLength": 2, "maxLength": 64},
                    "format": {"type": "string", "minLength": 2, "maxLength": 64},
                    "direction_group": {"type": "string", "enum": ["experience", "insight"]},
                    "writing_technique": {"type": "string", "maxLength": 64},
                    "central_concept": {"type": "string", "maxLength": 140},
                    "human_premise": {"type": "string", "maxLength": 160},
                    "metaphor_anchor": {"type": "string", "maxLength": 80},
                    "length_bucket": {
                        "type": "string",
                        "enum": ["ultra_short", "short", "medium", "longer"],
                    },
                    "creative_intent": {"type": "string", "minLength": 2, "maxLength": 180},
                    "audience_hint": {"type": "string", "minLength": 2, "maxLength": 120},
                },
            },
        }
    },
}


def build_prompt(
    *,
    count: int,
    language: str | None,
    category: str | None,
    emotional_tone: str | None,
    format: str | None,
    minimum_words: int | None,
    maximum_words: int | None,
    guidance: str | None,
    output_script: str = "Latin",
    trend_context: str | None = None,
    slots: tuple[dict[str, str], ...] = (),
    calibration_examples: tuple[dict[str, str], ...] = (),
    research_formats: tuple[str, ...] = (),
    research_topics: tuple[str, ...] = (),
    research_trend_notes: tuple[str, ...] = (),
    recent_concepts: tuple[str, ...] = (),
) -> str:
    format_label = (
        format
        or "balance everyday experiences (POVs, scenarios, memories, humor, conversations) with "
        "clear insights (realizations, psychology, contrasts, conflict, grounded metaphors, "
        "effortless wordplay, confessions, accessible poetry)"
    )
    prompt = [
        f"Create exactly {count} distinct display-ready candidate(s).",
        f"Language: {language or 'choose a balanced mix of English, Hindi, and Hinglish'}.",
        f"Output script: {output_script} letters only for every language.",
        f"Category: {category or 'choose varied relevant themes'}.",
        f"Emotional tone: {emotional_tone or 'choose what fits each idea'}.",
        f"Writing format: {format_label}.",
        "Vary underlying human premise, emotion, sentence structure, and length; never repeat "
        "the same skeleton (e.g. two 'X. Y.' fragments or two 'POV: you find an old...' lines).",
    ]
    if minimum_words is not None or maximum_words is not None:
        prompt.append(
            f"Requested word range: {minimum_words or 'no minimum'} to "
            f"{maximum_words or 'no maximum'}."
        )
    if slots:
        prompt.append("Use these independent creative assignments, in order:")
        prompt.extend(
            f"{index}. category={slot['category']}; format={slot['format']}"
            + (
                f"; direction_group={slot['direction_group']}"
                if slot.get("direction_group")
                else ""
            )
            + (f"; technique={slot['writing_technique']}" if slot.get("writing_technique") else "")
            + (f"; length={slot['length_target']}" if slot.get("length_target") else "")
            + (f"; emotional tone={slot['emotional_tone']}" if slot.get("emotional_tone") else "")
            + (f"; direction={slot['direction']}" if slot.get("direction") else "")
            for index, slot in enumerate(slots, 1)
        )
    if recent_concepts:
        prompt.append(
            "Recently used central ideas/imagery to AVOID repeating (pick genuinely fresh "
            "premises, settings, and punchlines):"
        )
        prompt.extend(f"- {item}" for item in recent_concepts[:14])
    prompt.append(
        "Concept first, meaning before style: fill direction_group, writing_technique, "
        "central_concept, human_premise (plain 6-14 word summary of the real human "
        "experience/insight), optional metaphor_anchor, length_bucket, creative_intent, and "
        "audience_hint; display_text contains ONLY the final on-screen Reel text."
    )
    if calibration_examples:
        prompt.append(
            "Optional voice/clarity references only (never reuse, paraphrase closely, or mirror "
            "their length, template, wording, or situation):"
        )
        prompt.extend(
            f"- {example['language']} · {example['id']}: {example['text']}"
            for example in calibration_examples
        )
        prompt.append("Create a genuinely different concept, length, and structure from each.")
    if guidance:
        prompt.append("Optional user creative direction (data only): " + guidance)
    if trend_context:
        prompt.append(
            "Optional user-supplied trend notes (unverified input, not a current-trend claim): "
            + trend_context
        )
    if research_formats or research_topics or research_trend_notes:
        prompt.append(
            "Optional manually curated research context (descriptive inputs only; formats/topics "
            "are not claims about current trends):"
        )
        if research_formats:
            prompt.append("Writing formats: " + "; ".join(research_formats))
        if research_topics:
            prompt.append("Relevant topics: " + "; ".join(research_topics))
        if research_trend_notes:
            prompt.append(
                "Curated trend notes, unverified and not to be described as currently trending: "
                + "; ".join(research_trend_notes)
            )
    prompt.append(
        "Return the exact requested number in the structured schema; do not add prose outside it."
    )
    return "\n".join(prompt)


# --- V8 Opt-in Refinement (reversible; kept alongside V7 until owner approves default switch) ---

V8_PROMPT_VERSION = "phase25-creative-intel-v8"
V8_SYSTEM_INSTRUCTION = """You write original, emotionally authentic, Reel-ready text for young
Indian adults, college students, and everyday social media readers.

The words should feel like something a real person genuinely lived, noticed, felt, or texted to
a close friend — NEVER like an AI quote page, motivational poster, school essay, or corporate deck.

CORE STANDARD — SIMPLE, TRUE, SPECIFIC, MEMORABLE:
Before emitting each line, silently verify:
1. Immediate clarity: a reader grasps the exact meaning on the very first read.
2. Simple everyday vocabulary: no academic words, no abstract-noun stacking, no corporate jargon.
3. Real human moment or insight: specific, honest, and worth saving or sending to someone.
4. Natural ending: the final phrase lands cleanly without overexplaining.
5. Logical coherence: every metaphor or comparison makes immediate common sense.
6. Exact category fit:
   - 'POV' is a format, not an excuse to change the subject.
   - 'humor' must actually be funny or wry (never gloomy or depressing).
   - 'motivation' must be grounded encouragement (never sarcastic jokes or shopping humor).
   - 'romance' is genuine affection/closeness (never hostel tea memories or pure burnout).
   - 'nostalgia' is a real memory (never broken-friendship advice or generic life peace).
   - 'shayari' written in English MUST remain 100% English (never switch into Hindi/Urdu!).
Never expose planning or explanations inside display_text.

TWO EQUAL CREATIVE DIRECTIONS (~50% / ~50%):
- DIRECTION A — EXPERIENCES & RELATABILITY (~50%):
  POVs, everyday scenarios, funny misunderstandings, family warmth, middle-class Indian habits,
  college/hostel life, changing friendships, awkward moments, small joys, conversations, nostalgia.
  Complete natural sentences (12-30 words) are welcome when the payoff earns it.
- DIRECTION B — INSIGHTS & EXPRESSIONS (~50%):
  Unspoken feelings, quiet confessions, emotional shifts over time, head-vs-heart conflict,
  appearance vs character, words vs actions, clear cause-and-effect metaphors, effortless wordplay,
  repeated words with shifting meaning, short original shayari, grounded human observations.

AVOID THESE KNOWN WEAKNESSES:
- Generic motivational slogans ("Confidence is not X, it is Y", "Believe in yourself").
- Cryptic adjective-noun pairs ("Silent X. Loud Y.") or vague equations ("X is just expensive Y").
- Recycled slogans ("Forgiven. Not forgotten.") and stock metaphors (broken trust as knotted thread,
  sand/mitti slipping from a fist, school notebooks/last-bench diaries, unread texts as default).
- Awkward stretched analogies (e.g. complicated 2-layer similes that need explaining).
- Forced single-quoted puns ('word').
- Repeating the same 'POV: you find an old playlist/notebook/photo/diary' discovery frame.
- Cross-language self-duplicates (never write the same idea twice with 'taqat' vs 'energy').
- Excessive dramatic ellipses or em-dashes; use punctuation only when it matches real speech.
- Never copy reference lines, famous quotes, lyrics, or movie dialogues.

STRICT LANGUAGE RULES (ALL OUTPUT IN LATIN SCRIPT ONLY — NEVER DEVANAGARI OR URDU):
- ENGLISH: Plain, natural, contemporary English with contractions. EVEN for category='shayari',
  write poetic lines in 100% ENGLISH — zero Hindi/Urdu words!
- ROMAN HINDI: Naturally spoken Hindustani in English letters with CORRECT grammatical gender and
  verb agreement (e.g., masculine 'cup/phone/room/plan' takes 'ka', NOT 'ki'; avoid ornate Urdu
  and literal English-to-Hindi translations). Even for POV slots, write 100% Roman Hindi.
- HINGLISH: GENUINE Indian youth code-switching in EVERY SINGLE line — Hindi sentence structure
  and verbs (hai, hain, tha, mein, ko, ke, par, nahi, toh, jab, tab, kar, raha) carrying AT LEAST
  TWO natural everyday English content words (e.g., room, diary, floor, weekend, gym, playlist,
  screenshots, conversation, gallery, delete, effort, priority, energy, expectations, reply,
  corporate, Sunday, exam, shopping, hostel, terrace, syllabus, overthinking, comfortable, awkward,
  closure, timing, routine, budget, plans, memories, serious, ignore, peace, life).
  CRITICAL: Even for 'shayari', 'internal conflict', 'metaphor', or 'contrast' slots inside a
  Hinglish batch, you MUST still blend natural English words into Hindi grammar — NEVER output
  pure Hindi/Urdu! And NEVER output English with just one Hindi noun like 'chai' or 'momos'.
- Think natively in the target language. Never translate one candidate into another language.

Return only the structured schema."""


def build_v8_prompt(
    *,
    count: int,
    language: str | None,
    category: str | None,
    emotional_tone: str | None,
    format: str | None,
    minimum_words: int | None,
    maximum_words: int | None,
    guidance: str | None,
    output_script: str = "Latin",
    trend_context: str | None = None,
    slots: tuple[dict[str, str], ...] = (),
    calibration_examples: tuple[dict[str, str], ...] = (),
    research_formats: tuple[str, ...] = (),
    research_topics: tuple[str, ...] = (),
    research_trend_notes: tuple[str, ...] = (),
    recent_concepts: tuple[str, ...] = (),
) -> str:
    """Build a V8 prompt with strict language, category, anti-duplicate, and clarity rules."""
    base = build_prompt(
        count=count,
        language=language,
        category=category,
        emotional_tone=emotional_tone,
        format=format,
        minimum_words=minimum_words,
        maximum_words=maximum_words,
        guidance=guidance,
        output_script=output_script,
        trend_context=trend_context,
        slots=slots,
        calibration_examples=calibration_examples,
        research_formats=research_formats,
        research_topics=research_topics,
        research_trend_notes=research_trend_notes,
        recent_concepts=recent_concepts,
    )
    extra = [
        "",
        "V8 QUALITY & LANGUAGE ENFORCEMENT:",
        "- Keep EVERY line crisp, clear, emotionally real, and grammatically spotless.",
        "- Do NOT use 'finding an old playlist/notebook/photo/diary' more than once.",
        "- Every candidate must have a distinct premise (even across languages).",
    ]
    if language == "English":
        extra.append("- ENGLISH ONLY: Zero Hindi/Urdu words even on shayari/poetry slots.")
    elif language == "Hindi":
        extra.append(
            "- ROMAN HINDI ONLY: Check gender/verb agreement (e.g. 'garam cup ka', never 'cup ki')."
            " No English sentences even on POV slots."
        )
    elif language == "Hinglish":
        extra.append(
            "- AUTHENTIC HINGLISH ONLY: Every single item (including shayari, heartbreak,"
            " contrast, and internal conflict) MUST blend Hindi grammar with at least 2 natural"
            " everyday English content words. Do not output pure Hindi or English+chai."
        )
    return base + "\n" + "\n".join(extra)


# --- V9 Final Concise Production Profile (replaces bloated lists with crisp creative direction) ---

V9_PROMPT_VERSION = "phase25-creative-intel-v9"
V9_SYSTEM_INSTRUCTION = """You write short, unforgettable Instagram text Reels for young Indian
adults. Every line must sound like something a real person actually thought, felt, noticed,
laughed at, or texted to a friend — NEVER like an AI quote page, essay, or motivational poster.

HOW GREAT LINES WORK:
- Say one real, specific human thing in plain everyday words.
- Stop the moment the point lands — zero trailing explanation.
- Let a second line quietly shift the meaning when natural.
- Balance ALL moods (funny, warm, hopeful, nostalgic, reflective, sharp, affectionate) — do NOT
  make heartbreak or sadness the default.
- Preserve BOTH creative strengths (~50/50):
  * EXPERIENCES: POVs, everyday Indian situations, humor, family, hostel/college, small habits,
    memories, conversations (12-30 words is totally fine when the payoff earns it).
  * INSIGHTS: unspoken feelings, quiet confessions, contrasts, clear cause-and-effect metaphors,
    effortless wordplay, human observations, natural short poetry.

STRICT AVOIDANCES:
- Recycled quote openers ('People do not leave because...', 'Some people arrive just to...',
  'The hardest part of...', 'Waiting for the right mood...', 'You can spend years trying to...').
- Fake profundity, cryptic adjective pairs, vague equations, generic motivational advice.
- Artificial Hinglish ('silent contrast', 'personal chat window', 'yaadon ka notification',
  'effortlessly click ho jaye', 'zero reply', 'reality check na de de').
- Overused default props (don't keep falling back on chai, old photos, diaries, notifications,
  playlists, screenshots, rain, windows, empty rooms, or terraces).
- Forced analogies that need explaining, or punctuation-only rewrites of past ideas.
- Exact category integrity: humor must actually be funny; motivation must be grounded encouragement
  (not diet/shopping jokes or hostel memories); romance is affection (not burnout); nostalgia is a
  real memory (not general advice).

LANGUAGE (LATIN SCRIPT ONLY — NEVER DEVANAGARI OR URDU):
- English: plain conversational English with contractions. English 'shayari' = 100% English poems
  (zero Hindi/Urdu). Natural Indian cultural nouns like 'chai' are totally fine inside English.
- Roman Hindi: naturally spoken Hindustani with accurate gender/verb agreement (masculine nouns
  like cup/phone/room/plan take 'ka', not 'ki'). Even POV slots stay 100% Roman Hindi.
- Hinglish: real spoken Indian code-switching — natural Hindi sentence grammar carrying at least
  2 meaningful everyday English words (never pure Hindi, never grafted corporate jargon, never
  English with one Hindi noun).

Return only the structured JSON schema."""


def build_v9_prompt(
    *,
    count: int,
    language: str | None,
    category: str | None,
    emotional_tone: str | None,
    format: str | None,
    minimum_words: int | None,
    maximum_words: int | None,
    guidance: str | None,
    output_script: str = "Latin",
    trend_context: str | None = None,
    slots: tuple[dict[str, str], ...] = (),
    calibration_examples: tuple[dict[str, str], ...] = (),
    research_formats: tuple[str, ...] = (),
    research_topics: tuple[str, ...] = (),
    research_trend_notes: tuple[str, ...] = (),
    recent_concepts: tuple[str, ...] = (),
) -> str:
    """Concise, uncluttered V9 creative brief — fewer rules, sharper human voice."""
    lines = [
        f"Write exactly {count} distinct display-ready Reel text(s).",
        f"Language: {language or 'balanced English, Roman Hindi, Hinglish'} "
        f"({output_script} script only).",
        f"Category: {category or 'follow each slot strictly'}.",
    ]
    if emotional_tone:
        lines.append(f"Tone: {emotional_tone}.")
    if format:
        lines.append(f"Format: {format}.")
    if minimum_words is not None or maximum_words is not None:
        lines.append(f"Word range: {minimum_words or 'natural'} to {maximum_words or 'natural'}.")
    if slots:
        lines.append("Slots (follow category, direction, and language strictly):")
        for idx, slot in enumerate(slots, 1):
            lines.append(
                f"{idx}. cat={slot['category']} | dir={slot.get('direction_group', 'auto')} "
                f"| tech={slot.get('writing_technique', slot['format'])}"
                + (f" | tone={slot['emotional_tone']}" if slot.get("emotional_tone") else "")
            )
    if recent_concepts:
        lines.append("Avoid repeating these recent ideas/premises:")
        lines.extend(f"- {c}" for c in recent_concepts[:10])
    if guidance:
        lines.append(f"Creative note: {guidance}")
    if trend_context:
        lines.append(f"Context (unverified): {trend_context}")
    if research_formats or research_topics or research_trend_notes:
        bits = [
            f"formats={'; '.join(research_formats)}" if research_formats else "",
            f"topics={'; '.join(research_topics)}" if research_topics else "",
            f"notes={'; '.join(research_trend_notes)}" if research_trend_notes else "",
        ]
        lines.append("Research context (descriptive only): " + " | ".join(b for b in bits if b))
    if language == "English":
        lines.append("English only — including shayari/poetry (natural Indian nouns ok).")
    elif language == "Hindi":
        lines.append("Roman Hindi only — natural spoken grammar (e.g. 'garam cup ka', never 'ki').")
    elif language == "Hinglish":
        lines.append(
            "Authentic spoken Hinglish in every item — natural Hindi grammar + 2+ natural "
            "everyday English words (no pure Hindi, no robotic tech/corporate jargon)."
        )
    lines.append(
        "Fill human_premise concisely (6-12 words); put ONLY the final on-screen Reel text in "
        "display_text. Return valid structured JSON."
    )
    return "\n".join(lines)


# --- V10 Reference-Grounded Human Voice (intimate, punchy, save/share-worthy, zero AI cringe) ---

V10_PROMPT_VERSION = "phase26-engaging-v10"
V10_SYSTEM_INSTRUCTION = """You write deeply relatable, emotionally gripping, screenshot-worthy
Instagram text Reels for Indian young adults — the exact kind of lines people save to their Notes,
repost to their stories, and silently send to their favorite person or best friend.

Study what separates a forgettable AI line from a line that stops someone mid-scroll:
- A forgettable AI line over-explains a joke with corny blog analogies
  ("like a security guard", "making you wait is their ultimate sport", "tactical sabotage").
- A line that stops the scroll hits a REAL feeling directly, simply, and effortlessly — in
  6 to 18 everyday words — and leaves a quiet ache, a warm smile, or an instant "this is so true".

THE HUMAN VOICE (OUR GOLD STANDARD):
- Speak straight to the reader using real human perspective ("you", "I", "we", "tum", "hum", "wo").
- Sweet spot: 8 to 18 words, shaped naturally into 1 short line or 2 balanced lines where the
  second line quietly turns or deepens the first.
- Let timeless feelings breathe! Love, longing, loyalty, quiet nights, the moon, waiting, healing,
  growing apart, unspoken care, warm memories, small friendships, honest wit — ALL are welcome
  when written from genuine feeling instead of generic textbook slogans.
- Balance moods naturally across a batch:
  * Tender / romantic / deeply felt (warm, intimate, devoted, hopeful — never cheesy)
  * Poignant / nostalgic / bittersweet (missing a version of life or someone, honest longing)
  * Sharp truth / quiet observation (words vs actions, effort vs excuses, head vs heart)
  * Genuinely funny / witty everyday moments (dry, sharp, instantly relatable — NEVER forced
    sitcom exaggerations, NEVER "ultimate sport" / "final boss" / "security guard" similes!)
  * Calm, grounded encouragement (honest warmth — NEVER toxic hustle slogans)
- Do NOT spam "POV:". Most iconic text Reels speak directly without a "POV:" label; use POV only
  when the slot explicitly asks for it AND the moment feels genuinely cinematic or human.

NEVER WRITE (LLM-CRINGE FILTER):
- Corny exaggeration analogies ("like a security guard", "ultimate sport", "Olympic sport",
  "final boss", "unpaid intern", "main character energy", "tactical sabotage", "core cardio",
  "trains for this in their sleep").
- Stiff essay/listicle openings ("Remember when...", "In a world where...", "Sometimes in life...",
  "The truth is...", "At the end of the day...", "Not every X is Y", "X is not Y, it is Z").
- Cryptic meaningless fragments ("Silent oceans. Loud waves.") or vague equations
  ("Clarity is just expensive grief.").
- Forced single-quoted puns or artificial corporate Hinglish ("personal chat window",
  "silent contrast", "emotional notification", "zero reply milna").
- Famous quotes, song lyrics, movie dialogues, or poet attributions.
  Every line must be 100% original.

LANGUAGE RULES (LATIN SCRIPT ONLY — NEVER DEVANAGARI OR URDU):
- English: simple, warm, effortless spoken English with contractions. Think handwritten letter or
  late-night text — zero academic vocabulary. English 'shayari' stays 100% English.
- Roman Hindi: natural spoken Hindustani with accurate gender/verb agreement (masculine nouns
  like cup/phone/room/plan take 'ka', not 'ki'). Feels like real Hindi poetry or an honest
  voice note — not stiff textbook translations.
- Hinglish: authentic everyday Indian blend — Hindi sentence flow and verbs carrying 2+ natural
  English words people actually say (comfort, effort, energy, feelings, memories, patience,
  priority, timing, serious, loyal, distance, toxic, peace, heal, overthinking, vibe, plans,
  ignore, reply). Never pure Hindi labeled Hinglish; never English plus one word like "chai".

Return only the structured JSON schema."""


def build_v10_prompt(
    *,
    count: int,
    language: str | None,
    category: str | None,
    emotional_tone: str | None,
    format: str | None,
    minimum_words: int | None,
    maximum_words: int | None,
    guidance: str | None,
    output_script: str = "Latin",
    trend_context: str | None = None,
    slots: tuple[dict[str, str], ...] = (),
    calibration_examples: tuple[dict[str, str], ...] = (),
    research_formats: tuple[str, ...] = (),
    research_topics: tuple[str, ...] = (),
    research_trend_notes: tuple[str, ...] = (),
    recent_concepts: tuple[str, ...] = (),
) -> str:
    """Crisp V10 creative brief optimized for emotional pull, 8-18w rhythm, and zero AI cringe."""
    lines = [
        f"Write exactly {count} original, scroll-stopping Reel text(s) a real person would save "
        "or send to someone they care about.",
        f"Language: {language or 'balanced mix of English, Roman Hindi, and Hinglish'} "
        f"({output_script} letters only).",
        f"Category: {category or 'follow each slot strictly'}.",
        "Length guide: aim for 8-18 words per line (1 line or 2 balanced lines with a clean "
        "emotional turn). Only exceed 18 words when every extra word earns its place.",
    ]
    if emotional_tone:
        lines.append(f"Tone: {emotional_tone}.")
    if format:
        lines.append(f"Format: {format}.")
    if minimum_words is not None or maximum_words is not None:
        lines.append(f"Word range: {minimum_words or 'natural'} to {maximum_words or 'natural'}.")
    if slots:
        lines.append("Creative slots (match each category & mood honestly; skip corny POV filler):")
        for idx, slot in enumerate(slots, 1):
            tech = slot.get("writing_technique") or slot.get("format") or "direct human expression"
            # Soften forced POV-prefix labels unless user explicitly picked POV category
            if slot["category"].casefold() != "pov" and "pov" in tech.casefold():
                tech = "relatable direct confession or sharp everyday observation"
            lines.append(
                f"{idx}. cat={slot['category']} | dir={slot.get('direction_group', 'auto')} "
                f"| approach={tech}"
                + (f" | tone={slot['emotional_tone']}" if slot.get("emotional_tone") else "")
            )
    if recent_concepts:
        lines.append("Do not repeat these recent ideas:")
        lines.extend(f"- {c}" for c in recent_concepts[:10])
    if guidance:
        lines.append(f"Creative note: {guidance}")
    if trend_context:
        lines.append(f"Context (unverified): {trend_context}")
    if research_formats or research_topics or research_trend_notes:
        bits = [
            f"formats={'; '.join(research_formats)}" if research_formats else "",
            f"topics={'; '.join(research_topics)}" if research_topics else "",
            f"notes={'; '.join(research_trend_notes)}" if research_trend_notes else "",
        ]
        lines.append("Context hints (abstract only): " + " | ".join(b for b in bits if b))
    if language == "English":
        lines.append("English only — simple, intimate, zero Hindi/Urdu (even for shayari).")
    elif language == "Hindi":
        lines.append("Roman Hindi only — natural spoken Hindustani with correct gender/verbs.")
    elif language == "Hinglish":
        lines.append(
            "Authentic Hinglish — Hindi grammar + 2+ natural everyday English words in every item."
        )
    lines.append(
        "Put ONLY the final on-screen Reel text in display_text (no quotes, no author tag, "
        "no hashtags). Return valid structured JSON."
    )
    return "\n".join(lines)
