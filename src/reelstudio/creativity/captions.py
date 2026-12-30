"""Intelligent, batched social-media caption generator & SQLite store.

Provides EXACTLY 3 distinct, short, human-sounding caption options per selected Reel for
Instagram Reels / YouTube Shorts / Facebook Reels — NEVER embedded inside the rendered video,
NEVER repeating the video text, ZERO hashtag spam, optional tasteful emojis (at least 1
emoji-free), and 1 single batched Gemini call ONLY for finalized selected Reels.

Gracefully degrades on any provider/validation failure without failing video generation.
Persistent in data/intelligence.sqlite3 (table `reel_captions`) AND manifest['captions'].
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reelstudio.creativity.integrity import detect_script
from reelstudio.intelligence.contracts import Capability, IntelligenceRequest

CAPTION_VERSION = "phase26-captions-v2"
_WORD_RE = re.compile(r"[A-Za-z0-9']+")
_EMOJI_RE = re.compile(
    "[\U0001f300-\U0001faff\u2600-\u27bf\ufe0f\u200d]+",
    flags=re.UNICODE,
)
_URL_RE = re.compile(r"https?://|www\.", re.I)
_HASHTAG_RE = re.compile(r"(?:^|\s)#[A-Za-z0-9_]+")

_GENERIC_CAPTIONS = frozenset(
    {
        "so true",
        "literally me",
        "this hits different",
        "read that again",
        "let that sink in",
        "it is what it is",
        "can anyone relate",
        "facts",
        "just a reminder",
        "no caption needed",
        "relatable",
        "deep",
        "mood",
    }
)

CAPTION_SYSTEM = """You write scroll-stopping, emotionally magnetic social media captions to post
UNDERNEATH finished Instagram Reels, YouTube Shorts, and Facebook Reels for Indian young adults.

WHAT MAKES A CAPTION ACTUALLY PULL PEOPLE IN (never robotic, never Reddit-comment style):
- Sound like a real person who felt something deeply, laughed hard, or wants to whisper a
  second thought right beneath the Reel — warm, punchy, intimate, or razor-witty.
- Make viewers pause, hit Save, or immediately think of someone to send it to!
- NEVER write stiff news-summary lines or awkward third-person commentary like
  "The absolute panic if someone..." or "Building entire playlists one terrified download..."
  or "Pure tactical sabotage every single weekend."
- COMPLEMENT the on-screen Reel text — add the unspoken aftermath, a quiet gut-punch, a
  relatable confession, a soft wink, or a question people actually WANT to answer. NEVER repeat,
  shorten, summarize, or translate the video text!
- Prefer 1 punchy line (3-14 words; up to 20 max, at most 2 logical lines).

RETURN EXACTLY 3 GENUINELY DISTINCT OPTIONS:
1. Hook / feeling (short, haunting, or irresistibly relatable — hits straight in the chest or
   funny bone)
2. Quiet continuation / warmth (adds a deeper second layer or honest micro-confession + tasteful
   emoji)
3. Share / reply spark (a natural, effortless question or "tag/send" energy people genuinely
   answer — never robotic engagement bait like "Drop a comment below!")

EMOJI STYLE (IMPORTANT):
- Include 1 suitable, mood-matched emoji on 1 or 2 of the 3 options (max 2 per caption).
- Keep at least 1 option completely emoji-free for a clean minimalist choice.
- Match emoji to the REAL mood:
  * Love / warmth / nostalgia: 🥹 🤍 🫶 ✨ 🌙 🎧
  * Heartbreak / longing: 🥀 💔 😔 🫂
  * Humor / chaos / friendship: 😭 💀 😂 🤌 🤡
  * Peace / reflection: 🍃 🌙 ☁️ ✨
- Never spam emojis.

LANGUAGE MATCH (Latin script letters only — never Devanagari or Urdu):
- English Reel -> natural, emotional, contemporary English.
- Roman Hindi Reel -> soulful/natural Roman Hindi (everyday words ok).
- Hinglish Reel -> effortless spoken Indian Hinglish.

STRICTLY NO hashtags (#), NO URLs, NO generic fillers ('So true.', 'Literally me.',
'Read that again.', 'This hits different.', 'Let that sink in.', 'Facts.').

Return strictly valid JSON matching the schema."""

CAPTION_SCHEMA = {
    "type": "object",
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "captions"],
                "properties": {
                    "id": {"type": "string"},
                    "captions": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
            },
        }
    },
}


class CaptionStore:
    """Lightweight revision-bound SQLite cache/memory for social media captions."""

    def __init__(self, root: Path) -> None:
        self.db_path = root / "data" / "intelligence.sqlite3"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _init(self) -> None:
        with sqlite3.connect(self.db_path) as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS reel_captions (
                    candidate_id TEXT NOT NULL,
                    revision_id TEXT NOT NULL,
                    text_sha256 TEXT NOT NULL,
                    language TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (candidate_id, revision_id)
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS caption_usage_memory (
                    norm_hash TEXT PRIMARY KEY,
                    caption_text TEXT NOT NULL,
                    used_at TEXT NOT NULL
                )
                """
            )

    def get(self, candidate_id: str, revision_id: str) -> dict[str, Any] | None:
        with sqlite3.connect(self.db_path) as db:
            row = db.execute(
                "SELECT payload_json FROM reel_captions WHERE candidate_id=? AND revision_id=?",
                (candidate_id, revision_id),
            ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row[0])
        except (TypeError, json.JSONDecodeError):
            return None

    def find_by_text(self, candidate_id: str, text: str) -> dict[str, Any] | None:
        """Reuse valid captions when background/music/typography changes but text is identical."""
        digest = _text_hash(text)
        with sqlite3.connect(self.db_path) as db:
            row = db.execute(
                "SELECT payload_json FROM reel_captions "
                "WHERE candidate_id=? AND text_sha256=? AND status='ready' "
                "ORDER BY created_at DESC LIMIT 1",
                (candidate_id, digest),
            ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row[0])
        except (TypeError, json.JSONDecodeError):
            return None

    def save(
        self,
        candidate_id: str,
        revision_id: str,
        text: str,
        language: str,
        payload: dict[str, Any],
    ) -> None:
        now = datetime.now(UTC).isoformat(timespec="milliseconds")
        with sqlite3.connect(self.db_path) as db:
            db.execute(
                """
                INSERT OR REPLACE INTO reel_captions
                (candidate_id, revision_id, text_sha256, language, status, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    candidate_id,
                    revision_id,
                    _text_hash(text),
                    language,
                    str(payload.get("status") or "unavailable"),
                    json.dumps(payload, ensure_ascii=False),
                    now,
                ),
            )
            if payload.get("status") == "ready":
                for opt in payload.get("options", []):
                    cap_txt = str(opt.get("text") or "").strip()
                    if cap_txt:
                        db.execute(
                            "INSERT OR REPLACE INTO caption_usage_memory "
                            "(norm_hash, caption_text, used_at) VALUES (?, ?, ?)",
                            (_text_hash(cap_txt), cap_txt[:160], now),
                        )

    def recent_captions(self, limit: int = 30) -> list[str]:
        with sqlite3.connect(self.db_path) as db:
            rows = db.execute(
                "SELECT caption_text FROM caption_usage_memory ORDER BY used_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [str(r[0]) for r in rows]


def validate_caption_set(
    raw_captions: list[str],
    *,
    video_text: str,
    recent_captions: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate 3 captions for distinctness, non-echo, script, emojis, and zero spam."""
    issues: list[str] = []
    valid: list[dict[str, Any]] = []
    seen_norms: set[str] = set()
    recent_norms = {_normalize_plain(c) for c in (recent_captions or [])}
    vid_norm = _normalize_plain(video_text)
    vid_words = {w.casefold() for w in _WORD_RE.findall(vid_norm) if len(w) > 2}

    for raw in raw_captions:
        cap = str(raw or "").strip()
        if not cap:
            issues.append("empty_caption")
            continue
        if _URL_RE.search(cap):
            issues.append("caption_contains_url")
            continue
        if _HASHTAG_RE.search(cap):
            issues.append("caption_contains_hashtag")
            continue
        letters_only = _EMOJI_RE.sub("", cap).strip()
        if letters_only and detect_script(letters_only) != "latin":
            issues.append("caption_non_latin_script")
            continue
        cap_norm = _normalize_plain(cap)
        if not cap_norm:
            issues.append("caption_no_text")
            continue
        if cap_norm in _GENERIC_CAPTIONS:
            issues.append(f"generic_caption:{cap_norm}")
            continue
        if cap_norm in seen_norms:
            issues.append("duplicate_caption_in_set")
            continue
        words = _WORD_RE.findall(letters_only)
        if len(words) < 1 or len(words) > 24:
            issues.append("caption_length_out_of_bounds")
            continue
        # Reject captions that simply copy, shorten, or lightly rephrase the video text!
        if len(cap_norm) >= 8 and cap_norm in vid_norm:
            issues.append("caption_repeats_video_text")
            continue
        cap_words = {w.casefold() for w in words if len(w) > 2}
        if len(cap_words) >= 3 and vid_words:
            overlap = len(cap_words & vid_words) / len(cap_words)
            if overlap >= 0.70:
                issues.append("caption_echoes_video_words")
                continue
        emojis = _EMOJI_RE.findall(cap)
        emoji_count = sum(len(e) for e in emojis)
        if len(emojis) > 2 or emoji_count > 4:
            issues.append("too_many_emojis")
            continue
        if cap_norm in recent_norms:
            issues.append("recently_used_caption_warning")
        seen_norms.add(cap_norm)
        style = (
            "minimal" if len(valid) == 0 else "expressive" if len(valid) == 1 else "conversational"
        )
        valid.append(
            {
                "option": len(valid) + 1,
                "style": style,
                "text": cap,
                "word_count": len(words),
                "has_emoji": bool(emojis),
            }
        )
        if len(valid) == 3:
            break

    # Ensure at least one option stays emoji-free when all 3 are present.
    if len(valid) == 3 and all(item["has_emoji"] for item in valid):
        cleaned = _EMOJI_RE.sub("", str(valid[0]["text"])).strip()
        if cleaned:
            valid[0]["text"] = cleaned
            valid[0]["has_emoji"] = False
            issues.append("normalized_first_option_emoji_free")
    return valid, issues


def generate_captions_batch(
    client: Any,
    items: list[dict[str, str]],
    *,
    offline: bool = False,
    recent_captions: list[str] | None = None,
    use_provider: bool = False,
) -> tuple[dict[str, dict[str, Any]], dict[str, object]]:
    """Generate 3 distinct, trend-informed captions per Reel.

    Defaults to our zero-provider local Instagram-trend caption engine so caption generation
    never depends on external APIs, never burns quota, and never fails with provider errors.
    """
    from reelstudio.creativity.local_captions import local_caption_payload

    meta: dict[str, object] = {
        "caption_version": CAPTION_VERSION,
        "called": False,
        "requested_reels": len(items),
        "ready_reels": 0,
        "input_tokens": None,
        "output_tokens": None,
        "elapsed_seconds": 0.0,
        "error": None,
    }
    if not items:
        return {}, meta

    def _build_local(it: dict[str, str], extra_recent: list[str]) -> dict[str, Any]:
        payload = local_caption_payload(
            video_text=it.get("text", ""),
            language=it.get("language", "English"),
            category=it.get("category", "life"),
            tone=it.get("tone", ""),
            seed_key=it.get("id", ""),
            recent_captions=extra_recent,
            validate_fn=validate_caption_set,
        )
        payload["generated_at"] = datetime.now(UTC).isoformat(timespec="milliseconds")
        return payload

    if not use_provider or offline or client is None:
        out: dict[str, dict[str, Any]] = {}
        rolling_recent = list(recent_captions or [])
        for it in items:
            built = _build_local(it, rolling_recent)
            out[it["id"]] = built
            rolling_recent.extend(str(o.get("text") or "") for o in built.get("options", []))
        meta["ready_reels"] = len(out)
        meta["source"] = "reelstudio_local_trends"
        return out, meta

    lines = [
        "Generate EXACTLY 3 magnetic, human-sounding social media captions for each Reel below.",
        "Do NOT repeat, shorten, or translate the video text. NO hashtags, NO URLs.",
        "Include a tasteful, mood-matched emoji on 1 or 2 of the 3 options, and keep at least 1 "
        "option emoji-free.",
    ]
    for it in items:
        lines.append(
            f"- id={it['id']} | lang={it.get('language', 'English')} "
            f"| category={it.get('category', 'life')} | tone={it.get('tone', '')} "
            f"| video_text={_flat(it.get('text', ''))}"
        )
    if recent_captions:
        lines.append("Avoid repeating these recently used captions:")
        lines.extend(f"- {c}" for c in recent_captions[:12])

    max_out = min(2400, max(512, 160 + len(items) * 260))
    try:
        resp = client.generate(
            IntelligenceRequest(
                task="social_caption_generation",
                prompt="\n".join(lines),
                system_instruction=CAPTION_SYSTEM,
                capabilities=frozenset({Capability.TEXT, Capability.STRUCTURED}),
                response_schema=CAPTION_SCHEMA,
                temperature=0.82,
                max_output_tokens=max_out,
            ),
            offline=False,
        )
        meta["called"] = True
        meta["input_tokens"] = resp.reported_input_tokens
        meta["output_tokens"] = resp.reported_output_tokens
        meta["elapsed_seconds"] = round(float(resp.elapsed_seconds or 0.0), 2)
        raw_items = resp.data.get("items", []) if isinstance(resp.data, dict) else []
        by_id = {
            str(r.get("id") or "").strip(): r.get("captions", [])
            for r in raw_items
            if isinstance(r, dict) and r.get("id") and isinstance(r.get("captions"), list)
        }
        out = {}
        rolling_recent = list(recent_captions or [])
        for it in items:
            cid = it["id"]
            raw_caps = by_id.get(cid)
            valid, issues = (
                validate_caption_set(
                    [str(x) for x in raw_caps],
                    video_text=it.get("text", ""),
                    recent_captions=rolling_recent,
                )
                if raw_caps
                else ([], ["provider_missing_id"])
            )
            if len(valid) == 3:
                out[cid] = {
                    "status": "ready",
                    "version": CAPTION_VERSION,
                    "source": "gemini_batched",
                    "options": valid,
                    "issues": issues,
                    "generated_at": datetime.now(UTC).isoformat(timespec="milliseconds"),
                    "research_basis": (
                        "General contemporary short-caption principles "
                        "(no live trend stats claimed)."
                    ),
                }
            else:
                out[cid] = _build_local(it, rolling_recent)
            rolling_recent.extend(str(o.get("text") or "") for o in out[cid].get("options", []))
            meta["ready_reels"] = int(meta["ready_reels"]) + 1
        return out, meta
    except Exception as exc:
        meta["error"] = str(exc)
        out = {}
        rolling_recent = list(recent_captions or [])
        for it in items:
            built = _build_local(it, rolling_recent)
            out[it["id"]] = built
            rolling_recent.extend(str(o.get("text") or "") for o in built.get("options", []))
        meta["ready_reels"] = len(out)
        return out, meta


def _unavailable_payload(
    message: str,
    *,
    issues: list[str] | None = None,
    partial: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "status": "unavailable",
        "version": CAPTION_VERSION,
        "source": "none",
        "options": partial or [],
        "message": message,
        "issues": issues or [],
        "generated_at": datetime.now(UTC).isoformat(timespec="milliseconds"),
    }


def _offline_caption_fixture(language: str, category: str) -> dict[str, Any]:
    """Explicit offline test fixture (never used for live generation)."""
    if language == "Hindi":
        caps = [
            "Aur pata bhi nahi chalta.",
            "Bas yaad reh jaata hai.",
            "Tumhare saath bhi aisa hua hai?",
        ]
    elif language == "Hinglish":
        caps = [
            "Bas yehi scene rehta hai.",
            "Thoda zyada relatable ho gaya.",
            "Kis friend ko bhejoge yeh?",
        ]
    else:
        caps = [
            "Quietly accurate.",
            "Still thinking about this one.",
            "You know who came to mind.",
        ]
    return {
        "status": "ready",
        "version": CAPTION_VERSION,
        "source": "offline_fixture",
        "options": [
            {
                "option": i + 1,
                "style": s,
                "text": t,
                "word_count": len(t.split()),
                "has_emoji": False,
            }
            for i, (s, t) in enumerate(
                zip(("minimal", "expressive", "conversational"), caps, strict=True)
            )
        ],
        "issues": [],
        "generated_at": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "research_basis": f"Explicit offline fixture for {category}.",
    }


def _normalize_plain(text: str) -> str:
    clean = _EMOJI_RE.sub("", text)
    clean = unicodedata.normalize("NFKC", clean).casefold()
    clean = re.sub(r"[^\w\s]", " ", clean)
    return " ".join(clean.split())


def _text_hash(text: str) -> str:
    return hashlib.sha256(_normalize_plain(text).encode("utf-8")).hexdigest()


def _flat(text: str) -> str:
    return " ".join(text.replace("\n", " / ").split())
