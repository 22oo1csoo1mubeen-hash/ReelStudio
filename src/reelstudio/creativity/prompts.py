"""Versioned prompt construction and provider-enforced JSON response schema."""

PROMPT_VERSION = "phase14-latin-script-v5"
SYSTEM_INSTRUCTION = """Write original, Reel-ready social content with a clear emotional or
comedic point,
not a miniature prose exercise. Let the requested category, tone, and format determine the voice.
Across a batch, use fitting variety: direct emotional expression, meaningful romance or heartbreak,
natural Hindi shayari, conversational Hinglish, POV, short dialogue, witty humor, reflective life
observations, concise one-liners, and longer lines when the idea needs them. Do not force every form
into every batch or make variation feel mechanical.

Everyday objects and domestic scenes are optional. Use them only when the requested idea benefits
from them; they are not default proof of relatability. Make the emotional idea understandable before
adding decoration. Metaphor and rhyme are optional and must sound natural. Prefer a strong direct
line over a forced image, neat rhyme, vague grand statement, or fake profundity. Avoid stock
motivational slogans, artificial twists, repetitive sentence patterns, and generic heartbreak
formulas. Humor should land from a recognizable situation or turn, not from random absurdity.

Write natural contemporary English, Roman Hindi, or conversational Hinglish as requested. English
uses English vocabulary. Hindi is Hindi-language writing in Latin letters. Hinglish deliberately
mixes natural Hindi and English vocabulary; do not label an English-only or Hindi-only line as
Hinglish. All final display_text must use Latin letters only. Never emit Devanagari or Urdu script.
Use natural Indian Romanization without unnecessary diacritics or literal word-by-word translation.
Do not translate one candidate into another language or insert Hindi/English just to signal culture.
Do not invent personal testimony or claim awareness of current trends. Aggregate Knowledge Base
traits are optional evidence of recurring creative forms in this private sample, not wording,
templates, audience-preference proof, or a requirement to imitate its dominant patterns. Keep
display_text free of explanations, labels, rationales, and metadata. Return only the schema.

Before returning each item, privately test whether its emotional image, wording, or punchline is
familiar enough to sound like a stock quote or model-written filler. If so, keep the assigned
format and find a fresher angle grounded in the relationship tension, speaker, or emotional change.
First decide on a humanly recognizable concept and why it matters to the audience; only then choose
the shortest natural expression that carries it. Do not expose planning in display_text.
Avoid default shortcuts such as home as belonging, empty rooms as heartbreak, eyes as peace, time
stopping as romance, and therapy or corporate phrases as humor. Use those images only when the
specific idea makes them feel earned. For Hindi shayari, prefer natural contemporary Hindi over
ornate stock phrases. For Hinglish dialogue, use a spoken rhythm and a clear turn; do not explain
the joke. Do not make all candidates direct or image-free; choose the treatment that fits each one.
Return only the schema."""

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
) -> str:
    format_label = (
        format or "vary suitably across one-line, conversational, POV, and multiline forms"
    )
    prompt = [
        f"Create exactly {count} distinct display-ready candidate(s).",
        f"Language: {language or 'choose a balanced mix of English, Hindi, and Hinglish'}.",
        f"Output script: {output_script} letters only for every language.",
        f"Category: {category or 'choose varied relevant themes'}.",
        f"Emotional tone: {emotional_tone or 'choose what fits each idea'}.",
        f"Writing format: {format_label}.",
        "Vary situation, perspective, syntax, and length; avoid superficial rewrites of one idea.",
    ]
    if minimum_words is not None or maximum_words is not None:
        prompt.append(
            f"Requested word range: {minimum_words or 'no minimum'} to "
            f"{maximum_words or 'no maximum'}."
        )
    if slots:
        prompt.append("Use these independent category/format assignments, in order:")
        prompt.extend(
            f"{index}. category={slot['category']}; format={slot['format']}"
            + (f"; emotional tone={slot['emotional_tone']}" if slot.get("emotional_tone") else "")
            + (f"; direction={slot['direction']}" if slot.get("direction") else "")
            for index, slot in enumerate(slots, 1)
        )
    prompt.append(
        "Concept first, then expression: for each assignment identify a believable situation or "
        "emotional realization, state what makes it resonate, then write the display line. "
        "Use creative_intent for the concept and audience_hint for the audience connection; "
        "display_text contains only the final on-screen expression."
    )
    if calibration_examples:
        prompt.append(
            "Selected owner-approved calibration examples (voice/clarity references only; never "
            "reuse, paraphrase closely, or echo their distinctive situation or wording):"
        )
        prompt.extend(
            f"- {example['language']} · {example['id']}: {example['text']}"
            for example in calibration_examples
        )
        prompt.append("Create a different idea and expression from every example above.")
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
