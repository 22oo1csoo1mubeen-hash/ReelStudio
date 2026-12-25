"""Deterministic quality checks with explicit evidence and uncertainty."""

from __future__ import annotations

import json
import subprocess
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any

from reelstudio.originality.engine import OriginalityEngine
from reelstudio.originality.models import CreativeFingerprint
from reelstudio.quality.models import AssessmentInput, CheckResult, QualityAssessment
from reelstudio.rendering.tools import MediaTools

ASSESSMENT_VERSION = "1.1"


class QualityEngine:
    """Pre-render checks and bounded post-render media inspection."""

    def assess_pre_render(
        self,
        item: AssessmentInput,
        *,
        fingerprint: CreativeFingerprint | None = None,
        originality: OriginalityEngine | None = None,
        history: tuple[CreativeFingerprint, ...] = (),
    ) -> QualityAssessment:
        started = time.perf_counter()
        checks: list[CheckResult] = []
        evidence_missing: list[str] = []
        if not item.text.strip():
            checks.append(
                _check(
                    "content.nonempty",
                    "content",
                    "fail",
                    "Candidate text is empty.",
                    critical=True,
                    applicability="required",
                    recommendation="Supply the intended on-screen text before creating a brief.",
                )
            )
        else:
            checks.append(
                _check(
                    "content.nonempty",
                    "content",
                    "pass",
                    "Candidate text is nonempty.",
                    applicability="required",
                )
            )
        actual_script = _letter_script(item.text)
        if actual_script == "latin":
            checks.append(
                _check(
                    "content.script",
                    "language",
                    "pass",
                    "Latin-script text.",
                    applicability="required",
                )
            )
        else:
            checks.append(
                _check(
                    "content.script",
                    "language",
                    "fail",
                    f"Non-Latin script detected: {actual_script}.",
                    evidence={"detected_script": actual_script},
                    critical=True,
                    applicability="required",
                    recommendation=(
                        "Rewrite in natural English, Roman Hindi or Hinglish with Latin letters."
                    ),
                )
            )
        if item.language:
            from reelstudio.creativity.integrity import has_roman_hindi_marker

            has_hindi = has_roman_hindi_marker(item.text)
            normalized_language = item.language.casefold().replace(" ", "")
            mismatch = (normalized_language in {"hinglish"} and not has_hindi) or (
                normalized_language in {"hindi", "hi", "romanhindi"} and not has_hindi
            )
            checks.append(
                _check(
                    "content.language_metadata",
                    "language",
                    "warning" if mismatch else "pass",
                    "Language metadata may not describe the Latin-script text."
                    if mismatch
                    else "Language metadata is present.",
                    evidence={"language": item.language, "script": actual_script},
                    recommendation=(
                        "Review the language label; Hinglish and Roman Hindi need "
                        "Hindi lexical content."
                    )
                    if mismatch
                    else None,
                    applicability="required",
                )
            )
        else:
            evidence_missing.append("language metadata")
            checks.append(
                _check(
                    "content.language_metadata",
                    "language",
                    "not_assessed",
                    "No language metadata was supplied.",
                    applicability="required",
                )
            )

        words = item.text.split()
        chars = len(item.text.strip())
        if chars < 12:
            status, msg = (
                "review_required",
                "Very short text may lack enough context to carry the intended idea.",
            )
        elif chars > 240 or len(words) > 42:
            status, msg = "warning", "Text is long for a typical short-form on-screen expression."
        else:
            status, msg = "pass", "Text length is within the broad on-screen range."
        checks.append(
            _check(
                "content.length",
                "content",
                status,
                msg,
                evidence={"characters": chars, "words": len(words)},
                recommendation="Preserve the central thought and remove only expendable wording."
                if status != "pass"
                else None,
                applicability="required",
            )
        )
        checks.extend(
            (
                _check(
                    "content.clarity_review",
                    "content_quality",
                    "not_assessed",
                    "Clarity and grammar cannot be judged reliably by deterministic local rules.",
                    confidence=0.2,
                    recommendation=(
                        "Read the text aloud and check that its intended meaning is clear."
                    ),
                ),
                _check(
                    "content.emotional_review",
                    "emotional_relevance",
                    "not_assessed",
                    "Emotional authenticity and category fit need human judgment.",
                    confidence=0.2,
                    recommendation=(
                        "Review whether the emotion feels earned and fits its category."
                    ),
                ),
                _check(
                    "content.relatability_review",
                    "relatability",
                    "not_assessed",
                    "Relatability and originality of expression are not inferred from keywords.",
                    confidence=0.2,
                    recommendation="Check that the human situation is believable and distinct.",
                ),
            )
        )

        words_per_second = (
            2.6
            if item.language and item.language.casefold() in {"hindi", "roman hindi"}
            else 2.9
            if item.language and item.language.casefold() == "hinglish"
            else 3.2
        )
        estimate = (
            item.reading_seconds
            if item.reading_seconds is not None
            else max(1.0, len(words) / words_per_second)
        )
        duration = item.duration_seconds
        if duration is None:
            evidence_missing.append("proposed Reel duration")
            checks.append(
                _check(
                    "content.reading_time",
                    "readability",
                    "review_required",
                    "Reading time was estimated, but no proposed duration is available.",
                    evidence={"estimated_reading_seconds": round(estimate, 1)},
                    recommendation="Supply duration and confirm comfortable reading time.",
                    applicability="required",
                )
            )
        else:
            shortfall = estimate - duration
            status = "fail" if shortfall > 1.0 else "warning" if shortfall > -0.3 else "pass"
            checks.append(
                _check(
                    "content.reading_time",
                    "readability",
                    status,
                    "Estimated reading time exceeds the proposed duration."
                    if status == "fail"
                    else "Reading time is close to the proposed duration."
                    if status == "warning"
                    else "Estimated reading time fits the proposed duration.",
                    evidence={
                        "estimated_reading_seconds": round(estimate, 1),
                        "duration_seconds": duration,
                    },
                    recommendation="Increase duration or shorten the text."
                    if status != "pass"
                    else None,
                    critical=status == "fail",
                    applicability="required",
                )
            )

        lines = item.line_count if item.line_count is not None else item.text.count("\n") + 1
        status = "warning" if lines > 4 else "pass" if 1 <= lines <= 3 else "review_required"
        checks.append(
            _check(
                "content.line_count",
                "typography",
                status,
                f"Text uses {lines} line(s); 1–3 is usual; longer forms need review.",
                evidence={"line_count": lines},
                recommendation="Consider a natural line break or concise rewrite."
                if status != "pass"
                else None,
                applicability="required",
            )
        )

        font_size = item.typography.get("font_size") or item.typography.get("actual_font_size")
        if font_size is None:
            evidence_missing.append("resolved font size and measured text bounds")
            checks.append(
                _check(
                    "visual.typography_size",
                    "typography",
                    "not_assessed",
                    "Resolved font size and measured bounds were not supplied.",
                    applicability="optional",
                )
            )
        else:
            size = float(font_size)
            # Font size alone cannot prove fit or mobile readability; use only a warning band.
            status = "warning" if size < 20 or size > 220 else "pass"
            checks.append(
                _check(
                    "visual.typography_size",
                    "typography",
                    status,
                    f"Resolved size is {size:g}px; this heuristic is not a mobile-preview measure.",
                    evidence={"font_size_px": size},
                    confidence=0.45,
                    recommendation=(
                        "Inspect the encoded mobile preview and keep text comfortable to read."
                    )
                    if status != "pass"
                    else None,
                    applicability="required",
                )
            )

        if item.contrast_ratio is None:
            evidence_missing.append("measured text-background contrast")
            checks.append(
                _check(
                    "visual.contrast",
                    "readability",
                    "not_assessed",
                    "No sampled contrast measurement was supplied.",
                    applicability="optional",
                )
            )
        else:
            status = (
                "warning"
                if item.contrast_ratio < 2.5
                else "review_required"
                if item.contrast_ratio < 4.5
                else "pass"
            )
            checks.append(
                _check(
                    "visual.contrast",
                    "readability",
                    status,
                    f"Supplied contrast estimate is {item.contrast_ratio:.2f}:1.",
                    evidence={
                        "ratio": item.contrast_ratio,
                        "method": "caller-supplied measurement; not re-derived by this check",
                    },
                    recommendation="Adjust placement or use subtle localized contrast treatment."
                    if status != "pass"
                    else None,
                    applicability="required",
                )
            )
        if item.safe_area_ok is None:
            evidence_missing.append("measured safe-area result")
            checks.append(
                _check(
                    "visual.safe_area",
                    "typography",
                    "not_assessed",
                    "No measured text bounds or safe-area result was supplied.",
                    applicability="optional",
                )
            )
        else:
            checks.append(
                _check(
                    "visual.safe_area",
                    "typography",
                    "pass" if item.safe_area_ok else "fail",
                    "Measured text bounds are inside the configured safe area."
                    if item.safe_area_ok
                    else "Measured text bounds cross the configured safe area.",
                    critical=not item.safe_area_ok,
                    applicability="required",
                    recommendation=None
                    if item.safe_area_ok
                    else "Reposition or resize the text and remeasure.",
                )
            )

        if item.background_eligible is None:
            evidence_missing.append("background production eligibility")
            checks.append(
                _check(
                    "background.eligibility",
                    "production",
                    "not_assessed",
                    "Background eligibility is unknown.",
                    applicability="required",
                    recommendation="Confirm source provenance and intended use eligibility.",
                )
            )
        else:
            missing_source = item.background_eligible and not item.background_provenance
            status = (
                "fail"
                if not item.background_eligible
                else "review_required"
                if missing_source
                else "pass"
            )
            checks.append(
                _check(
                    "background.eligibility",
                    "production",
                    status,
                    "Background is marked eligible for production use."
                    if status == "pass"
                    else "Eligibility is asserted without source provenance."
                    if missing_source
                    else "Background is not cleared for production use.",
                    evidence={"provenance": item.background_provenance},
                    critical=not item.background_eligible,
                    applicability="required",
                    recommendation="Record source and rights evidence before production use."
                    if missing_source
                    else None,
                )
            )
        if not item.background_provenance:
            evidence_missing.append("background provenance")
        if item.text_background_fit is None:
            evidence_missing.append("text-background compatibility review")
            checks.append(
                _check(
                    "creative.background_fit",
                    "compatibility",
                    "not_assessed",
                    "Text-background meaning and visual fit lack reliable assessment.",
                    confidence=0.25,
                    recommendation="Check the emotional fit and available negative space.",
                    applicability="optional",
                )
            )
        else:
            checks.append(
                _check(
                    "creative.background_fit",
                    "compatibility",
                    "pass"
                    if item.text_background_fit == "suitable"
                    else "warning"
                    if item.text_background_fit == "uncertain"
                    else "fail",
                    f"Compatibility input is marked {item.text_background_fit}.",
                    evidence={"source": "provided creative-direction metadata"},
                    confidence=0.45,
                    recommendation="Review content and background together."
                    if item.text_background_fit != "suitable"
                    else None,
                    critical=item.text_background_fit == "unsuitable",
                )
            )

        if item.music_mood is None:
            evidence_missing.append("music editorial mood")
            if item.music_recommendation is None:
                checks.append(
                    _check(
                        "music.compatibility",
                        "music",
                        "not_assessed",
                        "No music mood metadata was supplied.",
                    )
                )
        else:
            intended = (item.tone or item.category or "").casefold()
            mismatch, mismatch_reason = _music_mismatch(intended, item.music_mood, None)
            if item.music_recommendation is None:
                checks.append(
                    _check(
                        "music.compatibility",
                        "music",
                        "warning" if mismatch else "pass",
                        mismatch_reason
                        if mismatch
                        else (
                            "Supplied editorial mood has no detected category conflict; "
                            "no audio was analyzed."
                        ),
                        evidence={"intended_tone": intended, "music_mood": item.music_mood},
                        confidence=0.4,
                        recommendation=(
                            "Replace this mood with a lighter, less emotionally "
                            "contradictory recommendation."
                        )
                        if mismatch
                        else None,
                    )
                )

        if item.music_recommendation is not None:
            options = item.music_recommendation.get("options", [])
            primary = options[0] if isinstance(options, (list, tuple)) and options else {}
            if not isinstance(primary, dict):
                primary = {}
            mood = str(primary.get("mood", item.music_mood or ""))
            intended = (item.tone or item.category or "").casefold()
            energy = str(primary.get("energy", ""))
            mismatch, mismatch_reason = _music_mismatch(intended, mood, energy)
            title = primary.get("track_title") or primary.get("title")
            artist = primary.get("artist_name")
            checks.append(
                _check(
                    "music.named_recommendation",
                    "music",
                    "warning" if mismatch else "pass" if title and artist else "not_assessed",
                    mismatch_reason
                    if mismatch
                    else (
                        "Persisted named recommendation and editorial metadata are attached; "
                        "no audio was analyzed."
                    )
                    if title and artist
                    else "No named track recommendation is available for this candidate.",
                    evidence={
                        "title": title,
                        "artist": artist,
                        "editorial_mood": mood or None,
                        "metadata_source": primary.get("metadata_source"),
                        "availability_status": primary.get("availability_status", "unknown"),
                        "rights_status": primary.get("licensing_note", "unknown"),
                        "acoustic_analysis": False,
                    },
                    confidence=0.45 if title else 0.2,
                    recommendation="Choose a lighter editorial direction for the playful content."
                    if mismatch
                    else None,
                    applicability="optional",
                )
            )
            checks.append(
                _check(
                    "music.compatibility",
                    "music",
                    "warning" if mismatch else "pass",
                    "Music mood appears inconsistent with the lighthearted content intent."
                    if mismatch
                    else (
                        "Mood metadata has no obvious conflict; no audio or acoustic "
                        "analysis was performed."
                    ),
                    evidence={"intended_tone": intended, "music_mood": item.music_mood},
                    confidence=0.4,
                    recommendation="Choose a lighter, lower-distraction direction."
                    if mismatch
                    else None,
                )
            )

        if item.originality is not None:
            decision = str(item.originality.get("decision", "review_required"))
            status = (
                "fail"
                if decision == "reject"
                else "not_assessed"
                if decision in {"not_assessed", "unknown", "missing"}
                else "review_required"
                if decision in {"warning", "review_required"}
                else "pass"
            )
            checks.append(
                _check(
                    "originality.history",
                    "originality",
                    status,
                    f"Phase 16 returned {decision}; evidence remains heuristic and local.",
                    evidence={
                        "decision": decision,
                        "comparison_count": item.originality.get("comparison_count", 0),
                        "signal_count": item.originality.get("signal_count", 0),
                    },
                    recommendation=(
                        "Review Phase 16 explanations and develop a distinct idea."
                        if status != "pass"
                        else None
                    ),
                    critical=decision == "reject",
                    applicability="optional" if status == "not_assessed" else "required",
                )
            )
        elif fingerprint is not None and originality is not None:
            decisions = [
                originality.compare(fingerprint, previous)
                for previous in history
                if previous.fingerprint_id != fingerprint.fingerprint_id
            ]
            hard = any(decision.decision == "reject" for decision in decisions)
            near = any(
                decision.decision in {"review_required", "warning"} for decision in decisions
            )
            checks.append(
                _check(
                    "originality.history",
                    "originality",
                    "fail" if hard else "review_required" if near else "pass",
                    "Phase 16 found an exact protected or duplicate match."
                    if hard
                    else "Phase 16 found similarity requiring review."
                    if near
                    else "No match was found in the supplied bounded history.",
                    evidence={
                        "comparisons": len(decisions),
                        "signal_count": sum(len(d.signals) for d in decisions),
                        "comparison_evidence": [
                            {
                                "compared_id": decision.compared_id,
                                "decision": decision.decision,
                                "reasons": list(decision.reasons),
                                "diversity_penalty": decision.diversity_penalty,
                                "signals": [
                                    {
                                        "dimension": signal.dimension,
                                        "score": signal.score,
                                        "confidence": signal.confidence,
                                        "reason": signal.reason,
                                        "method": signal.method,
                                    }
                                    for signal in decision.signals
                                ],
                            }
                            for decision in decisions[:12]
                        ],
                    },
                    recommendation="Review the Phase 16 explanations and develop a distinct idea."
                    if hard or near
                    else None,
                    critical=hard,
                )
            )
        else:
            evidence_missing.append("Phase 16 comparison history")
            checks.append(
                _check(
                    "originality.history",
                    "originality",
                    "not_assessed",
                    "Phase 16 history and fingerprint were not supplied.",
                    applicability="optional",
                )
            )
        existing_ids = {check.check_id for check in checks}
        checks.extend(
            check
            for check in _linked_evidence_checks(item.evidence)
            if check.check_id not in existing_ids
        )
        return _build(
            item.candidate_id,
            None,
            "pre_render",
            tuple(checks),
            tuple(sorted(set(evidence_missing))),
            evidence=item.evidence,
            elapsed_seconds=time.perf_counter() - started,
        )

    def assess_post_render(
        self,
        path: Path,
        tools: MediaTools,
        *,
        candidate_id: str,
        expected_size: tuple[int, int] = (1080, 1920),
        expected_duration: float | None = None,
        target: Path | None = None,
        evidence: dict[str, Any] | None = None,
        background_mode: str | None = None,
        expected_audio_streams: int = 0,
        text_visible_seconds: float | None = None,
        reading_seconds: float | None = None,
    ) -> QualityAssessment:
        started = time.perf_counter()
        checks: list[CheckResult] = []
        missing: list[str] = []
        if not path.is_file() or not path.stat().st_size:
            checks.append(
                _check(
                    "render.integrity",
                    "technical",
                    "fail",
                    "Rendered media is missing or empty.",
                    critical=True,
                    recommendation="Render the candidate again and inspect the renderer log.",
                )
            )
            return _build(candidate_id, str(path), "post_render", tuple(checks), ())
        command = [
            str(tools.ffprobe),
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                check=False,
            )
            if result.returncode:
                raise ValueError(result.stderr[-500:])
            payload = json.loads(result.stdout)
            video = next(
                (
                    stream
                    for stream in payload.get("streams", [])
                    if stream.get("codec_type") == "video"
                ),
                None,
            )
            if video is None:
                raise ValueError("No video stream found.")
            width, height = int(video.get("width", 0)), int(video.get("height", 0))
            duration = float(payload.get("format", {}).get("duration", 0))
            fps = _fraction(video.get("avg_frame_rate") or video.get("r_frame_rate"))
            audio_streams = sum(
                stream.get("codec_type") == "audio" for stream in payload.get("streams", [])
            )
            format_name = str(payload.get("format", {}).get("format_name", "unknown"))
            checks.append(
                _check(
                    "render.integrity",
                    "technical",
                    "pass",
                    "FFprobe found a readable video stream.",
                    evidence={
                        "width": width,
                        "height": height,
                        "duration_seconds": round(duration, 3),
                        "codec": video.get("codec_name"),
                        "size_bytes": path.stat().st_size,
                    },
                )
            )
            container_ok = any(name in format_name.casefold() for name in ("mp4", "mov"))
            checks.append(
                _check(
                    "render.container",
                    "technical",
                    "pass" if container_ok else "fail",
                    f"Container format is {format_name}.",
                    evidence={"format_name": format_name},
                    critical=not container_ok,
                    applicability="required",
                    recommendation="Export the approved MP4 container."
                    if not container_ok
                    else None,
                )
            )
            wrong = (width, height) != expected_size
            checks.append(
                _check(
                    "render.dimensions",
                    "technical",
                    "fail" if wrong else "pass",
                    f"Encoded dimensions are {width}×{height}; expected "
                    f"{expected_size[0]}×{expected_size[1]}.",
                    evidence={"actual": [width, height], "expected": list(expected_size)},
                    critical=wrong,
                    recommendation="Render at the intended portrait resolution." if wrong else None,
                    applicability="required",
                )
            )
            ratio = width / height if height else 0.0
            expected_ratio = expected_size[0] / expected_size[1]
            ratio_mismatch = abs(ratio - expected_ratio) > 0.005
            checks.append(
                _check(
                    "render.aspect_ratio",
                    "technical",
                    "fail" if ratio_mismatch else "pass",
                    f"Encoded aspect ratio is {ratio:.4f}; expected {expected_ratio:.4f}.",
                    evidence={"actual": ratio, "expected": expected_ratio},
                    critical=ratio_mismatch,
                    applicability="required",
                    recommendation="Render using the approved portrait canvas."
                    if ratio_mismatch
                    else None,
                )
            )
            if fps <= 0:
                checks.append(
                    _check(
                        "render.frame_rate",
                        "technical",
                        "fail",
                        "Frame rate is missing or invalid.",
                        critical=True,
                        applicability="required",
                    )
                )
            else:
                fps_mismatch = abs(fps - 30.0) > 0.1
                checks.append(
                    _check(
                        "render.frame_rate",
                        "technical",
                        "warning" if fps_mismatch else "pass",
                        f"Encoded frame rate is {fps:.3f} fps.",
                        evidence={"fps": fps},
                        recommendation="Confirm the nonstandard frame rate is intentional."
                        if fps_mismatch
                        else None,
                        applicability="required",
                    )
                )
            audio_mismatch = audio_streams != expected_audio_streams
            checks.append(
                _check(
                    "render.audio_policy",
                    "technical",
                    "fail" if audio_mismatch else "pass",
                    f"Encoded audio streams: {audio_streams}; expected: {expected_audio_streams}.",
                    evidence={
                        "audio_streams": audio_streams,
                        "policy": "silent owner-added Instagram audio"
                        if expected_audio_streams == 0
                        else "explicit audio stream policy",
                    },
                    critical=audio_mismatch,
                    applicability="required",
                    recommendation="Remove or add audio according to the requested render policy."
                    if audio_mismatch
                    else None,
                )
            )
            if expected_duration is None:
                missing.append("expected rendered duration")
                checks.append(
                    _check(
                        "render.duration",
                        "technical",
                        "review_required",
                        f"Encoded duration is {duration:.2f}s; no target was supplied.",
                        evidence={"actual_seconds": duration},
                    )
                )
            else:
                mismatch = abs(duration - expected_duration) > 0.25
                checks.append(
                    _check(
                        "render.duration",
                        "technical",
                        "fail" if mismatch else "pass",
                        f"Encoded duration is {duration:.2f}s; target is {expected_duration:.2f}s.",
                        critical=mismatch,
                        applicability="required",
                        recommendation="Check render timing and frame count." if mismatch else None,
                    )
                )
            decode = subprocess.run(
                [
                    str(tools.ffmpeg),
                    "-hide_banner",
                    "-nostdin",
                    "-v",
                    "error",
                    "-i",
                    str(path),
                    "-map",
                    "0:v:0",
                    "-f",
                    "null",
                    "-",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
                check=False,
            )
            decode_ok = decode.returncode == 0
            checks.append(
                _check(
                    "render.full_decode",
                    "technical",
                    "pass" if decode_ok else "fail",
                    "Full video decode passed." if decode_ok else "Full video decode failed.",
                    evidence={"return_code": decode.returncode},
                    critical=not decode_ok,
                    recommendation=None
                    if decode_ok
                    else "Inspect the encoded stream and rerender.",
                )
            )
            samples = []
            prior_pixels = None
            sample_times = sorted(
                {
                    round(duration * fraction, 3)
                    for fraction in (0.03, 0.25, 0.5, 0.75, 0.97)
                    if duration > 0
                }
            )
            for timestamp in sample_times:
                frame = subprocess.run(
                    [
                        str(tools.ffmpeg),
                        "-hide_banner",
                        "-nostdin",
                        "-v",
                        "error",
                        "-ss",
                        f"{timestamp:.3f}",
                        "-i",
                        str(path),
                        "-frames:v",
                        "1",
                        "-vf",
                        "scale=64:64",
                        "-f",
                        "rawvideo",
                        "-pix_fmt",
                        "rgb24",
                        "pipe:1",
                    ],
                    capture_output=True,
                    timeout=20,
                    check=False,
                )
                if frame.returncode == 0 and len(frame.stdout) == 64 * 64 * 3:
                    import numpy as np

                    pixels = np.frombuffer(frame.stdout, dtype=np.uint8).reshape((64, 64, 3))
                    mean = float(pixels.mean())
                    frame_delta = (
                        None
                        if prior_pixels is None
                        else float(
                            np.mean(np.abs(pixels.astype(np.int16) - prior_pixels.astype(np.int16)))
                        )
                    )
                    prior_pixels = pixels
                    samples.append(
                        {
                            "time_seconds": round(timestamp, 3),
                            "mean_rgb": round(mean, 2),
                            "near_black_fraction": round(
                                float(np.mean(np.max(pixels, axis=2) < 8)), 4
                            ),
                            "mean_absolute_rgb_delta": (
                                round(frame_delta, 4) if frame_delta is not None else None
                            ),
                        }
                    )
            if len(samples) < 3:
                missing.append("sampled encoded-frame visual checks")
                checks.append(
                    _check(
                        "render.sampled_frames",
                        "visual",
                        "review_required",
                        "Fewer than three distributed encoded frames could be sampled.",
                        applicability="required",
                    )
                )
            else:
                black = [sample for sample in samples if sample["near_black_fraction"] > 0.98]
                black_status = "fail" if len(black) >= 3 else "warning" if black else "pass"
                checks.append(
                    _check(
                        "render.sampled_frames",
                        "visual",
                        black_status,
                        "One or more sampled frames are almost entirely black."
                        if black
                        else (
                            f"{len(samples)} distributed encoded-frame samples decoded "
                            "and were not near-black."
                        ),
                        evidence={"samples": samples},
                        recommendation=(
                            "Inspect the timestamp; confirm any black frame or fade is intentional."
                        )
                        if black
                        else None,
                        critical=black_status == "fail",
                        applicability="required",
                    )
                )
                if background_mode == "moving_footage" and len(samples) > 1:
                    changes = [
                        sample["mean_absolute_rgb_delta"]
                        for sample in samples
                        if sample["mean_absolute_rgb_delta"] is not None
                    ]
                    static_run = sum(value < 0.05 for value in changes) >= 2
                    checks.append(
                        _check(
                            "motion.sampled_change",
                            "motion",
                            "warning" if static_run else "pass",
                            "Sampled moving footage has very little frame-level change; "
                            "a freeze is possible."
                            if static_run
                            else (
                                "Distributed samples show frame-level change; this does not "
                                "establish natural motion quality."
                            ),
                            evidence={
                                "timestamps_seconds": sample_times,
                                "mean_luminance_deltas": changes,
                                "method": "64x64 RGB mean deltas; coarse freeze screen",
                            },
                            confidence=0.35,
                            recommendation="Inspect the sampled sequence for an unintended freeze."
                            if static_run
                            else None,
                            applicability="optional",
                        )
                    )
                elif background_mode in {"static_photo", "animated_photo"}:
                    checks.append(
                        _check(
                            "motion.mode_policy",
                            "motion",
                            "pass",
                            f"{background_mode} is assessed under its declared mode; "
                            "no moving-video freeze rule is applied.",
                            evidence={"mode": background_mode},
                            applicability="required",
                        )
                    )
            if reading_seconds is not None and text_visible_seconds is not None:
                pacing_ok = text_visible_seconds >= reading_seconds + 0.3
                checks.append(
                    _check(
                        "render.text_visibility",
                        "readability",
                        "pass" if pacing_ok else "fail",
                        f"Text is visible for {text_visible_seconds:.2f}s; "
                        f"estimated reading need is {reading_seconds:.2f}s.",
                        evidence={
                            "text_visible_seconds": text_visible_seconds,
                            "reading_seconds": reading_seconds,
                        },
                        critical=not pacing_ok,
                        applicability="required",
                        recommendation="Increase text visibility duration or shorten the copy."
                        if not pacing_ok
                        else None,
                    )
                )
            elif reading_seconds is not None:
                missing.append("text visibility interval")
                checks.append(
                    _check(
                        "render.text_visibility",
                        "readability",
                        "not_assessed",
                        "Render evidence does not expose the exact text visibility interval.",
                        applicability="optional",
                    )
                )
            if evidence:
                checks.extend(_linked_evidence_checks(evidence))
            for name, detail in (
                (
                    "background quality and semantic suitability",
                    "No reliable local subject or aesthetic classifier is enabled.",
                ),
                (
                    "text-background compatibility",
                    "Renderer and brief semantic evidence were not linked to this inspection.",
                ),
                ("text bounds / clipping", "Renderer-measured text layout was not provided."),
                ("contrast", "Per-frame text-background contrast was not provided."),
                ("safe area", "Encoded text-region bounds were not provided."),
                (
                    "semantic aesthetics and subject suitability",
                    "No reliable local semantic/visual model is enabled.",
                ),
                (
                    "motion distraction",
                    "Three samples detect gross changes, not natural motion or pacing.",
                ),
                ("music-content match", "Soundtrack or editorial music metadata was not analyzed."),
            ):
                linked_typography = (evidence or {}).get("typography", {})
                linked_contrast = (evidence or {}).get("contrast", {})
                linked_safe = (evidence or {}).get("safe_area", {})
                linked_background = (evidence or {}).get("background", {})
                if name == "text bounds / clipping" and linked_typography.get("bounds_normalized"):
                    continue
                if (
                    name == "contrast"
                    and linked_contrast.get("post_treatment_p10_ratio") is not None
                ):
                    continue
                if name == "safe area" and isinstance(linked_safe.get("inside"), bool):
                    continue
                if name == "background quality and semantic suitability" and linked_background.get(
                    "frame_analysis"
                ):
                    name = "semantic background subject suitability"
                    detail = (
                        "Local metadata and frame metrics do not provide verified scene semantics."
                    )
                if name == "music-content match" and (evidence or {}).get("music_recommendation"):
                    continue
                missing.append(name)
                checks.append(
                    _check(
                        "render.missing." + name.replace(" ", "_"),
                        "visual",
                        "not_assessed",
                        detail,
                        applicability="optional",
                    )
                )
        except (
            OSError,
            subprocess.TimeoutExpired,
            ValueError,
            json.JSONDecodeError,
            StopIteration,
        ) as exc:
            checks.append(
                _check(
                    "render.integrity",
                    "technical",
                    "fail",
                    f"Media inspection failed: {type(exc).__name__}.",
                    evidence={"error": str(exc)[:500]},
                    critical=True,
                    recommendation="Verify FFprobe/FFmpeg availability and inspect the local file.",
                )
            )
        return _build(
            candidate_id,
            str(path),
            "post_render",
            tuple(checks),
            tuple(sorted(set(missing))),
            evidence=evidence or {},
            elapsed_seconds=time.perf_counter() - started,
        )


def _music_mismatch(intended: str, mood: str, energy: str | None) -> tuple[bool, str]:
    """Flag only clear metadata contradictions; editorial labels are not acoustic evidence."""
    target = intended.casefold()
    labels = mood.casefold()
    humorous = any(term in target for term in ("humor", "humour", "playful", "lighthearted"))
    friendship = "friendship" in target or target == "friends"
    heavy = any(
        term in labels
        for term in ("melancholy", "melancholic", "heartbreak", "sorrowful", "tragic")
    )
    if humorous and heavy:
        return (
            True,
            "Strongly melancholic editorial mood conflicts with explicitly humorous "
            "or playful content.",
        )
    if friendship and any(term in labels for term in ("heartbreak", "betrayal", "sorrowful")):
        return True, "Heartbreak-oriented editorial mood conflicts with friendship content."
    if humorous and energy and energy.casefold() in {"very_low", "low"} and heavy:
        return True, "Low-energy melancholic music metadata conflicts with lighthearted content."
    return False, ""


def _check(
    check_id: str,
    dimension: str,
    status: str,
    message: str,
    *,
    evidence: dict[str, Any] | None = None,
    confidence: float = 0.8,
    recommendation: str | None = None,
    critical: bool = False,
    applicability: str = "optional",
) -> CheckResult:
    feedback = {}
    if recommendation:
        component = (
            "background_eligibility"
            if check_id == "background.eligibility"
            else check_id.split(".")[0]
        )
        requires_new_content = check_id.startswith("originality.") or (
            check_id.startswith("content.") and status in {"warning", "fail"}
        )
        requires_rerender = check_id.startswith(("render.", "visual.", "background."))
        feedback = {
            "issue_code": check_id,
            "component": component,
            "severity": "critical" if critical else status,
            "confidence": confidence,
            "candidate_id": None,
            "suggested_action": recommendation,
            "requires_rerender": requires_rerender,
            "requires_new_content": requires_new_content,
            "owner_review_required": status in {"review_required", "warning"},
            "production_restriction": dimension == "production",
        }
    return CheckResult(
        check_id,
        dimension,
        status,
        message,
        evidence or {},
        confidence,
        recommendation,
        critical,
        applicability,
        feedback,
    )  # type: ignore[arg-type]


def _linked_evidence_checks(evidence: dict[str, Any]) -> list[CheckResult]:
    """Use composition-time measurements only when the caller validated their association."""
    checks: list[CheckResult] = []
    typography = evidence.get("typography", {})
    bounds = typography.get("bounds_normalized")
    if isinstance(bounds, list) and len(bounds) == 4:
        try:
            left, top, right, bottom = (float(value) for value in bounds)
            outside = left < 0 or top < 0 or right > 1 or bottom > 1
            checks.append(
                _check(
                    "visual.text_bounds",
                    "typography",
                    "fail" if outside else "pass",
                    "Measured text bounds extend beyond the encoded canvas."
                    if outside
                    else "Renderer-measured text bounds fit within the output canvas.",
                    evidence={
                        "normalized_bounds": bounds,
                        "source": "linked composition measurement",
                    },
                    critical=outside,
                    applicability="required",
                    recommendation="Reduce or reflow text so measured bounds stay on canvas."
                    if outside
                    else None,
                )
            )
        except (TypeError, ValueError):
            checks.append(
                _check(
                    "visual.text_bounds",
                    "typography",
                    "not_assessed",
                    "Linked text bounds are malformed.",
                )
            )
    else:
        checks.append(
            _check(
                "visual.text_bounds",
                "typography",
                "not_assessed",
                "Linked composition lacks normalized text bounds.",
            )
        )

    safe = evidence.get("safe_area", {})
    if isinstance(safe.get("inside"), bool):
        inside = bool(safe["inside"])
        checks.append(
            _check(
                "visual.safe_area",
                "typography",
                "pass" if inside else "fail",
                "Measured bounds remain inside the configured safe area."
                if inside
                else "Measured text crosses the configured safe area.",
                evidence={
                    "bounds": bounds,
                    "safe_area": safe.get("insets"),
                    "scope": safe.get("scope"),
                },
                critical=not inside,
                applicability="required",
                recommendation="Move or resize text clear of interface regions and rerender."
                if not inside
                else None,
            )
        )
    else:
        checks.append(
            _check(
                "visual.safe_area",
                "typography",
                "not_assessed",
                "Linked composition lacks a safe-area measurement.",
            )
        )

    contrast = evidence.get("contrast", {})
    ratio = contrast.get("post_treatment_p10_ratio")
    if isinstance(ratio, (int, float)):
        value = float(ratio)
        status = "fail" if value < 2.0 else "warning" if value < 4.5 else "pass"
        checks.append(
            _check(
                "visual.contrast",
                "readability",
                status,
                f"Composition measured post-treatment 10th-percentile contrast at {value:.2f}:1.",
                evidence={
                    **contrast,
                    "measurement_scope": (
                        "composition's sampled text region; not recovered from encoded composite"
                    ),
                },
                confidence=0.75,
                critical=status == "fail",
                applicability="required",
                recommendation="Adjust placement or use localized subtle treatment, then rerender."
                if status != "pass"
                else None,
            )
        )
    else:
        checks.append(
            _check(
                "visual.contrast",
                "readability",
                "not_assessed",
                "No linked text-region contrast value is available.",
            )
        )

    if typography.get("actual_font_size"):
        size = float(typography["actual_font_size"])
        checks.append(
            _check(
                "visual.resolved_typography",
                "typography",
                "warning" if size < 28 or size > 220 else "pass",
                f"Resolved {typography.get('font_family') or 'unknown font'} at {size:g}px.",
                evidence={
                    key: typography.get(key)
                    for key in (
                        "font_family",
                        "actual_font_size",
                        "weight",
                        "alignment",
                        "line_height",
                        "line_count",
                        "glyph_coverage",
                    )
                },
                recommendation=("Review mobile readability and fit; adjust size only where needed.")
                if size < 28 or size > 220
                else None,
                applicability="required",
            )
        )
    background = evidence.get("background", {})
    production_eligible = background.get("production_eligible")
    checks.append(
        _check(
            "background.eligibility",
            "production",
            "fail"
            if production_eligible is False
            else "pass"
            if production_eligible is True
            else "review_required",
            "Background is evaluation-only or not production-cleared."
            if production_eligible is False
            else "Background eligibility is evidenced."
            if production_eligible is True
            else "Background use rights/authorization are unresolved.",
            evidence={
                "production_eligible": production_eligible,
                "evaluation_only": background.get("evaluation_only"),
                "provenance": evidence.get("provenance", {}),
            },
            critical=production_eligible is False,
            applicability="required",
            recommendation=(
                "Replace with an individually accepted, eligible asset and verify rights."
            )
            if production_eligible is not True
            else None,
        )
    )
    frame_analysis = background.get("frame_analysis", [])
    if frame_analysis:
        luminance = [
            float(frame.get("mean_luminance", 0))
            for frame in frame_analysis
            if frame.get("mean_luminance") is not None
        ]
        edges = [
            float(frame.get("edge_strength_mean", 0))
            for frame in frame_analysis
            if frame.get("edge_strength_mean") is not None
        ]
        checks.append(
            _check(
                "background.measured_quality",
                "background",
                "pass",
                "Linked composition measurements include sampled background exposure and "
                "detail indicators; aesthetic quality remains subjective.",
                evidence={
                    "sample_count": len(frame_analysis),
                    "luminance_range": [min(luminance), max(luminance)] if luminance else None,
                    "edge_strength_mean": sum(edges) / len(edges) if edges else None,
                    "mode": background.get("mode"),
                    "source_quality": background.get("source_quality"),
                },
                confidence=0.55,
                applicability="optional",
            )
        )
    else:
        checks.append(
            _check(
                "background.measured_quality",
                "background",
                "not_assessed",
                "No linked sampled background frame metrics.",
                applicability="optional",
            )
        )
    if background.get("mode"):
        checks.append(
            _check(
                "background.mode",
                "background",
                "pass",
                f"Background mode is {background['mode']}; semantic scene suitability is "
                "not inferred from mode metadata.",
                evidence={"mode": background["mode"], "asset_id": background.get("asset_id")},
                applicability="required",
            )
        )
    return checks


def _fraction(value: object) -> float:
    try:
        numerator, denominator = str(value).split("/", 1)
        return float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0


def _build(
    candidate_id: str,
    asset_id: str | None,
    stage: str,
    checks: tuple[CheckResult, ...],
    missing: tuple[str, ...],
    *,
    evidence: dict[str, Any] | None = None,
    elapsed_seconds: float = 0.0,
) -> QualityAssessment:
    from dataclasses import replace

    checks = tuple(
        replace(check, feedback={**check.feedback, "candidate_id": candidate_id})
        if check.feedback
        else check
        for check in checks
    )

    def aggregate(selected: list[CheckResult], *, include_optional_warnings: bool = True) -> str:
        applicable = [check for check in selected if check.applicability != "not_applicable"]
        if any(check.critical and check.status == "fail" for check in applicable):
            return "fail"
        if any(
            check.applicability == "required"
            and check.status in {"not_assessed", "review_required"}
            for check in applicable
        ):
            return "review_required"
        if any(check.status == "warning" for check in applicable):
            return "warning"
        if include_optional_warnings and any(
            check.status == "review_required" for check in applicable
        ):
            return "review_required"
        return (
            "pass"
            if any(check.status != "not_assessed" for check in applicable)
            else "not_assessed"
        )

    technical_checks = [check for check in checks if check.dimension == "technical"]
    technical = aggregate(technical_checks)
    creative_checks = [
        check
        for check in checks
        if check.dimension
        in {
            "content",
            "language",
            "compatibility",
            "typography",
            "readability",
            "music",
        }
    ]
    creative = aggregate(creative_checks, include_optional_warnings=False)
    production_checks = [check for check in checks if check.dimension == "production"]
    production = aggregate(production_checks)
    overall = aggregate([check for check in checks if check.dimension != "production"])
    originality_checks = [check for check in checks if check.dimension == "originality"]
    originality_status = aggregate(originality_checks)
    scores: dict[str, float | None] = {}
    for dimension in sorted({check.dimension for check in checks}):
        dimension_checks = [check for check in checks if check.dimension == dimension]
        relevant = [check for check in dimension_checks if check.status != "not_assessed"]
        scores[dimension] = (
            round(
                sum(
                    {"pass": 1.0, "warning": 0.65, "review_required": 0.45, "fail": 0.0}[
                        check.status
                    ]
                    for check in relevant
                )
                / len(relevant)
                * 100,
                1,
            )
            if relevant
            else None
        )
    assessed = sum(check.status != "not_assessed" for check in checks)
    coverage = {
        "assessed_checks": assessed,
        "total_checks": len(checks),
        "ratio": round(assessed / len(checks), 3) if checks else 0.0,
        "required_unassessed": sum(
            check.applicability == "required" and check.status == "not_assessed" for check in checks
        ),
        "optional_unassessed": sum(
            check.applicability != "required" and check.status == "not_assessed" for check in checks
        ),
    }
    scored = [score for score in scores.values() if score is not None]
    overall_score = round(sum(scored) / len(scored), 1) if scored else None
    return QualityAssessment(
        assessment_id=str(uuid.uuid4()),
        candidate_id=candidate_id,
        rendered_asset_id=asset_id,
        stage=stage,  # type: ignore[arg-type]
        version=ASSESSMENT_VERSION,
        checks=checks,
        scores=scores,
        overall_score=overall_score,
        coverage=coverage,
        missing_evidence=missing,
        decision=overall,  # type: ignore[arg-type]
        creative_quality_status=creative,  # type: ignore[arg-type]
        technical_validity_status=technical,  # type: ignore[arg-type]
        originality_status=originality_status,  # type: ignore[arg-type]
        production_eligibility_status=production,  # type: ignore[arg-type]
        evidence=evidence or {},
        elapsed_seconds=elapsed_seconds,
    )


def _letter_script(text: str) -> str:
    scripts = {
        "latin" if "LATIN" in unicodedata.name(char, "") else "other"
        for char in text
        if char.isalpha()
    }
    if not scripts:
        return "unknown"
    return next(iter(scripts)) if len(scripts) == 1 else "mixed"
