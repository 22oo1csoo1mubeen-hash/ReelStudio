import importlib.util
import json
import os
import platform
import shutil
import sqlite3
import sys
import time
import uuid
import webbrowser
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

from reelstudio import __version__
from reelstudio.composition import CompositionEngine, CompositionSpec
from reelstudio.config import ConfigurationError, load_settings
from reelstudio.creativity.engine import ContentGenerationEngine, ContentGenerationError
from reelstudio.creativity.integrity import load_reference_text_hashes
from reelstudio.creativity.knowledge import write_reference_writing_audit
from reelstudio.creativity.models import ContentRequest
from reelstudio.creativity.reports import write_evaluation_report, write_gallery_with_status
from reelstudio.creativity.store import ContentStore
from reelstudio.direction import CreativeDirectionEngine, run_phase12_gallery
from reelstudio.direction.models import composition_request
from reelstudio.intelligence.config import load_intelligence_client
from reelstudio.intelligence.contracts import Capability, IntelligenceRequest
from reelstudio.intelligence.evaluation import run_evaluation
from reelstudio.knowledge.base import (
    KnowledgeError,
    build_knowledge,
    inspect_profile,
    knowledge_status,
    list_profiles,
    query_knowledge,
    run_benchmarks_and_write_report,
    validate_knowledge,
    validate_source_corpus,
)
from reelstudio.media.background_download import BackgroundProviderError, download_candidate
from reelstudio.media.background_gallery import write_background_gallery
from reelstudio.media.background_library import BackgroundLibrary
from reelstudio.media.background_models import (
    BackgroundBrief,
    BackgroundSearch,
)
from reelstudio.media.background_queries import build_search_queries
from reelstudio.media.background_service import BackgroundDiscovery
from reelstudio.media.background_settings import load_background_settings
from reelstudio.music import (
    MusicContext,
    MusicRecommendationEngine,
    MusicStore,
    OwnerMusicPreferences,
)
from reelstudio.music.catalog import AppleSearchCatalog, CatalogError
from reelstudio.music.gallery import write_phase15_gallery
from reelstudio.originality import CreativeMemory, OriginalityEngine
from reelstudio.originality.fingerprinting import (
    find_saved_brief,
    fingerprint_from_record,
    fingerprint_from_saved_brief,
)
from reelstudio.originality.gallery import write_phase16_gallery
from reelstudio.paths import ensure_project_directories, find_project_root
from reelstudio.quality import AssessmentInput, QualityEngine
from reelstudio.quality.evidence import (
    EvidenceAssociationError,
    build_evidence,
    verify_evidence_manifest,
)
from reelstudio.quality.gallery import write_quality_gallery
from reelstudio.quality.store import QualityStore
from reelstudio.ranking.adapters import load_brief_candidate, load_candidate_record
from reelstudio.ranking.corrections import apply_revision, plan_corrections
from reelstudio.ranking.engine import RankingEngine
from reelstudio.ranking.models import CandidateRecord, RankingPolicy
from reelstudio.ranking.store import RankingStore
from reelstudio.references.analysis import ReferenceAnalysisError, analyze_references
from reelstudio.references.annotations import AnnotationValidationError, annotate_reference
from reelstudio.references.database import ReferenceDatabaseError
from reelstudio.references.reports import (
    ReferenceReportError,
    ReportFormat,
    write_reference_report,
)
from reelstudio.references.semantic_providers import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_GROQ_MODEL,
    DEFAULT_OLLAMA_MODEL,
    GeminiSemanticAnalyzer,
    GroqSemanticAnalyzer,
    OllamaSemanticAnalyzer,
    SemanticProviderError,
)
from reelstudio.references.semantic_service import (
    get_semantic_status,
    run_semantic_analysis,
    write_semantic_report,
)
from reelstudio.references.service import get_reference as get_reference_record
from reelstudio.references.service import list_references as list_reference_records
from reelstudio.references.service import scan_references
from reelstudio.reliability import (
    BackupError,
    backup_state,
    cleanup_temporary_files,
    health_snapshot,
    recovery_snapshot,
    storage_snapshot,
    verify_backup,
)
from reelstudio.rendering.engine import PhotoReelRenderer, ReelRenderError
from reelstudio.rendering.gallery import run_gallery as run_static_gallery
from reelstudio.rendering.images import ImagePreparationError, inspect_photo
from reelstudio.rendering.knowledge import background_guidance
from reelstudio.rendering.quality_refinement import run_quality_refinement
from reelstudio.rendering.spec import ReelRenderSpec, RenderingSpecError
from reelstudio.rendering.tools import MediaToolError, resolve_media_tools
from reelstudio.rendering.unified import ReelRenderer
from reelstudio.rendering.validation import VideoValidationError, validate_video
from reelstudio.rendering.video import (
    MovingBackgroundRenderer,
    MovingVideoError,
    inspect_video,
)
from reelstudio.rendering.video_benchmark import run_video_benchmark
from reelstudio.rendering.video_spec import VideoRenderSpec, VideoRenderSpecError
from reelstudio.research.engine import ResearchEngine
from reelstudio.research.phase14_report import write_phase14_report
from reelstudio.research.reports import write_research_report
from reelstudio.research.watchlist import CreatorWatchlist
from reelstudio.typography.fonts import FontCatalog, FontLibraryError
from reelstudio.typography.gallery import (
    run_benchmark,
    run_final_gallery,
    run_gallery,
    run_refinement_gallery,
)
from reelstudio.typography.presets import (
    derive_typography_guidance,
    make_spec,
)
from reelstudio.typography.presets import presets as typography_presets
from reelstudio.typography.renderer import TypographyRenderer, TypographyRenderError
from reelstudio.typography.spec import TypographySpec, TypographyValidationError, script_for

app = typer.Typer(add_completion=False, help="ReelStudio local content generation system")
reference_app = typer.Typer(no_args_is_help=True, help="Manage local reference media")
knowledge_app = typer.Typer(
    no_args_is_help=True, help="Build and query the private creative knowledge base"
)
typography_app = typer.Typer(
    no_args_is_help=True, help="Design and render local multilingual text overlays"
)
static_app = typer.Typer(
    no_args_is_help=True, help="Render Reels from manually supplied photographs"
)
video_app = typer.Typer(
    no_args_is_help=True, help="Inspect and render Reels from manually supplied video footage"
)
compose_app = typer.Typer(
    no_args_is_help=True, help="Plan or render background-aware typography compositions"
)
render_app = typer.Typer(
    no_args_is_help=True, help="Render a silent Reel through the unified pipeline"
)
intelligence_app = typer.Typer(
    no_args_is_help=True, help="Use and inspect the local AI intelligence layer"
)
content_app = typer.Typer(
    no_args_is_help=True, help="Generate and review original multilingual content"
)
background_app = typer.Typer(
    no_args_is_help=True, help="Discover and review licensed background media"
)
direction_app = typer.Typer(
    no_args_is_help=True, help="Plan and render locally directed Reels from saved content"
)
research_app = typer.Typer(
    no_args_is_help=True, help="Collect and review permitted public creative research"
)
research_watchlist_app = typer.Typer(
    no_args_is_help=True, help="Manage the private creator watchlist"
)
trends_app = typer.Typer(
    no_args_is_help=True, help="Analyze permitted research and inspect local trend memory"
)
music_app = typer.Typer(
    no_args_is_help=True, help="Recommend music directions without attaching audio"
)
originality_app = typer.Typer(
    no_args_is_help=True, help="Inspect local originality and creative-diversity signals"
)
quality_app = typer.Typer(
    no_args_is_help=True, help="Assess creative and technical Reel quality locally"
)
ranking_app = typer.Typer(
    no_args_is_help=True, help="Rank candidate pools and plan bounded, evidence-driven corrections"
)
pipeline_app = typer.Typer(
    no_args_is_help=True, help="Run, resume and review the complete local Reel pipeline"
)
schedule_app = typer.Typer(help="Inspect and control local Windows daily Reel scheduling.")
reliability_app = typer.Typer(
    no_args_is_help=True, help="Check local health, storage and private backups."
)
reliability_app = typer.Typer(
    no_args_is_help=True, help="Check local health, storage and private backups."
)
_RESEARCH_CATEGORY_OPTION = typer.Option(
    [], "--category", help="Category; repeat for multiple categories."
)
_RESEARCH_LANGUAGE_OPTION = typer.Option(
    ["English", "Hindi", "Hinglish"],
    "--language",
    help="Language; repeat for multiple languages.",
)
_RESEARCH_OUTPUT_OPTION = typer.Option(None, "--output")
app.add_typer(reference_app, name="references")
app.add_typer(knowledge_app, name="knowledge")
app.add_typer(typography_app, name="typography")
app.add_typer(static_app, name="static")
app.add_typer(video_app, name="video")
app.add_typer(compose_app, name="compose")
app.add_typer(render_app, name="render")
app.add_typer(intelligence_app, name="intelligence")
app.add_typer(content_app, name="content")
app.add_typer(background_app, name="background")
app.add_typer(direction_app, name="direction")
app.add_typer(research_app, name="research")
research_app.add_typer(research_watchlist_app, name="watchlist")
research_app.add_typer(trends_app, name="trends")
app.add_typer(music_app, name="music")
app.add_typer(originality_app, name="originality")
app.add_typer(quality_app, name="quality")
app.add_typer(ranking_app, name="rank")
app.add_typer(pipeline_app, name="pipeline")
app.add_typer(schedule_app, name="schedule")
app.add_typer(reliability_app, name="reliability")
_REFERENCE_IDS_OPTION = typer.Option(
    None, "--id", help="Analyze only this reference identifier; may be repeated."
)
_REPORT_OUTPUT_OPTION = typer.Option(
    None,
    "--output",
    help="Optional path inside references/reports; defaults to a format-specific filename.",
)
_RELIABILITY_BACKUP_DESTINATION_OPTION = typer.Option(
    ..., "--destination", help="New backup directory outside the project root."
)
_RELIABILITY_RESTORE_BACKUP_OPTION = typer.Option(..., "--backup", exists=True, file_okay=False)
_RELIABILITY_RESTORE_DESTINATION_OPTION = typer.Option(
    ..., "--destination", help="New isolated directory; must not exist."
)
_TYPOGRAPHY_TEXT_ARGUMENT = typer.Argument(..., help="Original text to render.")
_TYPOGRAPHY_PRESET_OPTION = typer.Option("editorial", "--preset")
_TYPOGRAPHY_OUTPUT_OPTION = typer.Option(
    None, "--output", help="PNG output path; defaults to the private reports directory."
)
_TYPOGRAPHY_COLOR_OPTION = typer.Option("#FFFFFF", "--color")
_TYPOGRAPHY_SPEC_ARGUMENT = typer.Argument(..., exists=True, dir_okay=False)
_TYPOGRAPHY_RENDER_SPEC_OUTPUT_OPTION = typer.Option(
    None, "--output", help="PNG output path; defaults to the private reports directory."
)
_TYPOGRAPHY_GALLERY_OUTPUT_OPTION = typer.Option(None, "--output", help="Private output directory.")
_TYPOGRAPHY_REFINEMENT_OUTPUT_OPTION = typer.Option(
    None, "--output", help="Private refinement output directory."
)
_TYPOGRAPHY_FINAL_OUTPUT_OPTION = typer.Option(
    None, "--output", help="Private final gallery output directory."
)
_STATIC_SPEC_ARGUMENT = typer.Argument(..., exists=True, dir_okay=False)
_STATIC_INSPECT_ARGUMENT = typer.Argument(..., exists=True, dir_okay=False)
_STATIC_GALLERY_OUTPUT_OPTION = typer.Option(
    None, "--output", help="Private gallery output directory."
)
_STATIC_QUALITY_GALLERY_OUTPUT_OPTION = typer.Option(
    None, "--output", help="Private quality-refinement output directory."
)
_DIRECTION_OUTPUT_OPTION = typer.Option(..., "--output", help="Private JSON brief destination.")
_QUALITY_EVIDENCE_OPTION = typer.Option(
    None, "--evidence-file", help="Hash-verified evidence bound to this exact encoded output."
)
_STATIC_BENCHMARK_GALLERY_OPTION = typer.Option(
    ...,
    "--gallery",
    exists=True,
    file_okay=False,
    help="Completed local evaluation gallery directory.",
)
_VIDEO_BENCHMARK_OUTPUT_OPTION = typer.Option(
    None, "--output", help="Private benchmark output directory."
)


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version_option: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Display the ReelStudio version.",
        is_eager=True,
    ),
) -> None:
    if version_option:
        typer.echo(f"ReelStudio {__version__}")
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())


@app.command()
def version() -> None:
    """Display the ReelStudio version."""
    typer.echo(f"ReelStudio {__version__}")


@app.command()
def doctor() -> None:
    """Inspect local prerequisites and Phase 1 readiness."""
    root = find_project_root()
    failures: list[str] = []
    optional_missing: list[str] = []

    typer.echo("ReelStudio Doctor")
    typer.echo(f"Python: {platform.python_version()} ({platform.architecture()[0]})")
    typer.echo(f"OS: {platform.system()} {platform.release()} ({platform.machine()})")
    typer.echo(f"Project environment: {sys.prefix}")
    typer.echo(f"FFmpeg: {_tool_status('ffmpeg')}")
    typer.echo(f"FFprobe: {_tool_status('ffprobe')}")

    if not shutil.which("ffmpeg"):
        failures.append("FFmpeg is required for rendering and later validation.")
    if not shutil.which("ffprobe"):
        failures.append("FFprobe is required for media metadata inspection.")

    typer.echo("Required directories:")
    for name in ("config", "docs", "src", "tests", "output", "cache", "logs"):
        present = (root / name).is_dir()
        typer.echo(f"- {name}: {'available' if present else 'missing'}")
        if not present:
            failures.append(f"Required directory missing: {name}")

    try:
        settings = load_settings(root)
        typer.echo("Configuration: valid")
        typer.echo(f"Development phase: {settings.project.development_phase}")
    except ConfigurationError as exc:
        typer.echo("Configuration: invalid")
        typer.echo(str(exc))
        failures.append("Configuration validation failed.")

    for label, directory_name in (("Output", "output"), ("Cache", "cache")):
        directory = root / directory_name
        accessible = _directory_accessible(directory)
        typer.echo(f"{label} directory: {'accessible' if accessible else 'not accessible'}")
        if not accessible:
            failures.append(f"{label} directory is not accessible: {directory}")

    if importlib.util.find_spec("yaml") is not None:
        typer.echo(f"PyYAML: {_package_version('yaml')} (installed)")
    else:
        failures.append("PyYAML is required for configuration loading.")
        typer.echo("PyYAML: missing")

    typer.echo("Optional future dependencies:")
    for module_name, display_name in (("playwright", "Playwright"), ("cv2", "OpenCV")):
        try:
            __import__(module_name)
            status = "installed"
        except ImportError:
            status = "missing"
            optional_missing.append(display_name)
        typer.echo(f"- {display_name}: {status}")

    if failures:
        typer.echo("Readiness: NOT READY")
        raise typer.Exit(code=1)

    typer.echo("Readiness: READY")
    typer.echo(
        "Optional future dependencies missing:"
        if optional_missing
        else "Optional future dependencies:"
    )
    if optional_missing:
        typer.echo(", ".join(optional_missing))


@app.command()
def status() -> None:
    """Display project status and configuration."""
    root = find_project_root()
    try:
        settings = load_settings(root)
    except ConfigurationError as exc:
        typer.echo(f"Configuration error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo("Project: ReelStudio")
    typer.echo(f"Version: {settings.project.version}")
    typer.echo(f"Current development phase: {settings.project.development_phase}")
    typer.echo("Completed phases: Phases 0-13 (Phase 13 conditional development approval)")
    typer.echo("Phase 2 status: Reference collection and analysis completed and approved")
    typer.echo("Phase 3 status: Creative Knowledge Base completed and approved")
    typer.echo("Phase 4-8 status: Rendering stages completed and approved")
    typer.echo("Phase 9 status: AI intelligence layer completed and owner-approved")
    typer.echo("Phase 10 status: Multilingual content generation completed and owner-approved")
    typer.echo("Phase 11 status: Background discovery completed and owner-approved")
    typer.echo("Phase 12 status: Creative direction completed and owner-approved")
    typer.echo("Phase 13 status: Internet research in progress; pending research-quality approval")
    typer.echo(f"Daily Reel count: {settings.generation.daily_reel_count}")
    typer.echo(
        f"Resolution: {settings.generation.resolution_width}x"
        f"{settings.generation.resolution_height}"
    )
    typer.echo(f"Aspect ratio: {settings.generation.aspect_ratio}")
    typer.echo(f"Frame rate: {settings.generation.frame_rate} FPS")
    typer.echo(f"Languages: {', '.join(settings.generation.languages)}")
    typer.echo(f"Output directory: {root / settings.paths.output}")


@intelligence_app.command("providers")
def intelligence_providers() -> None:
    """List provider configuration, eligibility and capabilities without making requests."""
    try:
        client = load_intelligence_client(find_project_root())
    except ValueError as exc:
        typer.echo(f"Intelligence configuration invalid: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    for provider in client.provider_status():
        typer.echo(
            f"{provider.name}: configured={provider.configured}, eligible={provider.eligible}, "
            f"model={provider.model or 'n/a'}, capabilities={','.join(provider.capabilities)}"
        )
        if provider.note:
            typer.echo(f"  {provider.note}")


@intelligence_app.command("models")
def intelligence_models() -> None:
    """List locally verified model capabilities and verification dates."""
    from reelstudio.intelligence.registry import MODEL_REGISTRY

    for provider in MODEL_REGISTRY.values():
        typer.echo(
            f"{provider.provider}/{provider.model} [{provider.verified_on}] "
            f"free={provider.free_tier_eligible and provider.enabled}; "
            f"capabilities={','.join(sorted(cap.value for cap in provider.capabilities))}"
        )
        typer.echo(f"  {provider.availability_note}")


@intelligence_app.command("check")
def intelligence_check() -> None:
    """Check local config and credential presence without contacting a provider."""
    try:
        client = load_intelligence_client(find_project_root())
    except ValueError as exc:
        typer.echo(f"Configuration: invalid ({exc})", err=True)
        raise typer.Exit(code=2) from exc
    gemini = next(
        item for item in client.provider_status(include_mock=False) if item.name == "gemini"
    )
    typer.echo(f"Free-tier allowlist: eligible model {gemini.model}")
    typer.echo(f"Credential configured: {'yes' if gemini.configured else 'no'}")
    typer.echo("Provider connectivity and inference: not tested by this command")


@intelligence_app.command("mock")
def intelligence_mock() -> None:
    """Run a deterministic structured request offline."""
    client = load_intelligence_client(find_project_root())
    request = IntelligenceRequest(
        task="offline_smoke",
        prompt="Return one short original line.",
        capabilities=frozenset({Capability.TEXT, Capability.STRUCTURED}),
        template_id="creative_eval",
        language="English",
        response_schema={
            "type": "object",
            "required": ["response"],
            "properties": {"response": {"type": "string", "minLength": 1}},
        },
    )
    response = client.generate(request, offline=True)
    typer.echo(json.dumps(response.data, ensure_ascii=False))


@intelligence_app.command("usage")
def intelligence_usage() -> None:
    """Show local reservations and provider-reported token counters."""
    client = load_intelligence_client(find_project_root())
    for name in ("gemini", "groq", "mock"):
        typer.echo(f"{name}: {json.dumps(client.ledger.summary(provider=name), indent=2)}")
    typer.echo(
        "Estimated input tokens are local approximations; "
        "provider token fields are reported separately."
    )


@intelligence_app.command("evaluate")
def intelligence_evaluate(
    live: bool = typer.Option(
        False, "--live", help="Make synthetic-only requests to the configured free provider."
    ),
    resume: bool = typer.Option(
        True, "--resume/--no-resume", help="Reuse completed cases from the private local report."
    ),
    limit: int = typer.Option(
        10, "--limit", min=1, max=10, help="Run up to this many of the 10 synthetic cases."
    ),
) -> None:
    """Run 10 synthetic multilingual and multimodal cases; offline unless --live is supplied."""
    try:
        client = load_intelligence_client(find_project_root())
        report = run_evaluation(
            client,
            output_dir=find_project_root()
            / "references"
            / "reports"
            / "ai-intelligence"
            / "phase9-evaluation",
            offline=not live,
            resume=resume,
            max_cases=limit,
        )
    except ValueError as exc:
        typer.echo(f"Configuration invalid: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(
        f"Mode: {report['mode']}; "
        f"completed: {report['completed_cases']}/{report['requested_cases']}; "
        f"successful: {report['successes']}; failed: {report['failures']}"
    )
    typer.echo("Private report: references/reports/ai-intelligence/phase9-evaluation/evaluation.md")
    if report["failures"]:
        raise typer.Exit(code=1)


@content_app.command("generate")
def content_generate(
    language: str | None = typer.Option(
        None, "--language", help="English, Hindi, Hinglish, or automatic."
    ),
    mode: str = typer.Option("focused", "--mode", help="focused or mixed-language generation."),
    category: str | None = typer.Option(None, "--category"),
    tone: str | None = typer.Option(None, "--tone"),
    format_name: str | None = typer.Option(None, "--format"),
    count: int = typer.Option(5, "--count", min=1, max=18),
    guidance: str | None = typer.Option(None, "--guidance"),
    trend_context: str | None = typer.Option(
        None, "--trend-context", help="Optional user-supplied, unverified trend notes."
    ),
    research_format: Annotated[
        list[str] | None,
        typer.Option("--research-format", help="Manually curated writing format; repeatable."),
    ] = None,
    research_topic: Annotated[
        list[str] | None,
        typer.Option("--research-topic", help="Relevant research topic; repeatable."),
    ] = None,
    research_trend_note: Annotated[
        list[str] | None,
        typer.Option(
            "--research-trend-note",
            help="Manually curated, unverified trend note; repeatable.",
        ),
    ] = None,
    minimum_words: int | None = typer.Option(None, "--minimum-words", min=1),
    maximum_words: int | None = typer.Option(None, "--maximum-words", min=1),
    offline: bool = typer.Option(
        False, "--offline", help="Use explicit local mock fixtures without a provider request."
    ),
) -> None:
    """Generate one focused or mixed-language candidate batch."""
    normalized = {"english": "English", "hindi": "Hindi", "hinglish": "Hinglish"}
    selected = normalized.get(language.lower()) if language else None
    if language and selected is None:
        typer.echo("Language must be English, Hindi, or Hinglish.", err=True)
        raise typer.Exit(code=2)
    if mode not in {"focused", "mixed"}:
        typer.echo("Mode must be focused or mixed.", err=True)
        raise typer.Exit(code=2)
    if mode == "mixed" and selected is not None:
        typer.echo("Mixed mode chooses languages automatically; omit --language.", err=True)
        raise typer.Exit(code=2)
    try:
        request = ContentRequest(
            language=selected,
            category=category,
            emotional_tone=tone,
            format=format_name,
            count=count,
            minimum_words=minimum_words,
            maximum_words=maximum_words,
            creative_guidance=guidance,
            trend_context=trend_context,
            research_formats=tuple(research_format or ()),
            research_topics=tuple(research_topic or ()),
            research_trend_notes=tuple(research_trend_note or ()),
        )
        result = ContentGenerationEngine(
            find_project_root(), load_intelligence_client(find_project_root())
        ).generate(request, offline=offline)
    except (ValueError, ContentGenerationError) as exc:
        typer.echo(f"Content generation stopped: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Run: {result['run_id']} · {result['provider']}/{result['model']}")
    typer.echo(f"Usable: {result['usable']} · rejected: {result['rejected']}")
    for candidate in result["candidates"]:
        marker = "OK" if candidate["record_status"] == "usable" else "REJECTED"
        _echo_content(
            f"\n[{marker}] {candidate['language']} · "
            f"{candidate['primary_category']} · {candidate['format']}\n"
            f"{candidate['display_text']}"
        )


def _echo_content(value: str) -> None:
    """Keep persisted multilingual output from turning a successful command into a failure."""
    try:
        typer.echo(value)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        typer.echo(value.encode(encoding, errors="replace").decode(encoding))


@content_app.command("evaluate")
def content_evaluate(
    live: bool = typer.Option(
        False,
        "--live",
        help="Use configured verified free-tier Gemini; otherwise use local fixtures.",
    ),
    resume: bool = typer.Option(True, "--resume/--no-resume"),
    pilot: bool = typer.Option(
        False, "--pilot", help="Run the targeted six-candidate English/Hindi/Hinglish refinement."
    ),
    calibration: bool = typer.Option(
        False,
        "--calibration",
        help="Run the separate 12-candidate owner-calibrated prompt-v4 evaluation.",
    ),
    creative_approved: bool = typer.Option(
        False,
        "--creative-approved",
        help="Owner-reviewed the v3 pilot and approves starting the new 54-candidate evaluation.",
    ),
) -> None:
    """Run the focused creative pilot, then the separately gated full evaluation."""
    if (pilot or calibration) and not live:
        typer.echo(
            "The creative pilot requires --live; offline fixtures are not live candidates.",
            err=True,
        )
        raise typer.Exit(code=2)
    if (pilot or calibration) and creative_approved:
        typer.echo(
            "--creative-approved applies only to the full evaluation, not --pilot.", err=True
        )
        raise typer.Exit(code=2)
    try:
        root = find_project_root()
        engine = ContentGenerationEngine(root, load_intelligence_client(root))
        if pilot and calibration:
            typer.echo("Choose either --pilot or --calibration, not both.", err=True)
            raise typer.Exit(code=2)
        if pilot:
            result = engine.evaluate_creative_pilot(offline=False, resume=resume)
        elif calibration:
            result = engine.evaluate_calibration(resume=resume)
        elif live:
            if not creative_approved:
                typer.echo(
                    "Run reel content evaluate --live --pilot, review its private gallery, "
                    "then use --creative-approved only after approving the direction.",
                    err=True,
                )
                raise typer.Exit(code=2)
            progress = engine.store.evaluation_progress()
            missing = [
                language
                for language in ("english", "hindi", "hinglish")
                if progress.get(f"phase10-pilot:live:v3:{language}") != "complete"
            ]
            if missing:
                typer.echo(
                    "The complete live v3 creative pilot is required first; missing: "
                    + ", ".join(missing),
                    err=True,
                )
                raise typer.Exit(code=2)
            result = engine.evaluate(offline=False, resume=resume)
        else:
            result = engine.evaluate(offline=True, resume=resume)
    except ValueError as exc:
        typer.echo(f"Content evaluation configuration failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(
        f"Candidates: {result['candidate_total']}/{result['target']}; "
        f"usable={result['usable_total']}; complete={result['complete']}"
    )
    for item in result["results"]:
        label = f"batch {item['batch']}" if "batch" in item else "pilot"
        typer.echo(f"{item['language']} {label}: {item['status']}")
        if item.get("error"):
            typer.echo(item["error"])
    report = write_evaluation_report(find_project_root())
    writing_audit = write_reference_writing_audit(find_project_root())
    gallery = write_gallery_with_status(find_project_root())
    typer.echo(f"Private evaluation report: {report}")
    typer.echo(f"Private reference writing audit: {writing_audit}")
    typer.echo(f"Private review gallery: {gallery}")


@content_app.command("gallery")
def content_gallery(
    open_browser: bool = typer.Option(True, "--open/--no-open"),
) -> None:
    """Write and optionally open the private generated-content review gallery."""
    root = find_project_root()
    path = write_gallery_with_status(root)
    report = write_evaluation_report(root)
    writing_audit = write_reference_writing_audit(root)
    typer.echo(f"Private gallery: {path}")
    typer.echo(f"Private evaluation report: {report}")
    typer.echo(f"Private reference writing audit: {writing_audit}")
    if open_browser:
        try:
            import webbrowser

            webbrowser.open(path.resolve().as_uri())
        except OSError as exc:
            typer.echo(f"Could not open browser automatically: {exc}", err=True)


@content_app.command("validate")
def content_validate() -> None:
    """Recheck stored candidate language labels and refresh private review artifacts."""
    root = find_project_root()
    result = ContentStore(root).revalidate_hinglish_language()
    similarity = ContentStore(root).revalidate_calibration_similarity()
    typer.echo(
        f"Hinglish candidates checked: {result['checked']}; "
        f"reclassified rejected: {result['reclassified_rejected']}"
    )
    if result["by_prompt_version"]:
        typer.echo(f"Reclassified by prompt version: {result['by_prompt_version']}")
    typer.echo(
        f"Calibration similarity checked: {similarity['checked']}; "
        f"too-close candidates rejected: {similarity['reclassified_rejected']}"
    )
    report = write_evaluation_report(root)
    writing_audit = write_reference_writing_audit(root)
    gallery = write_gallery_with_status(root)
    typer.echo(f"Private evaluation report: {report}")
    typer.echo(f"Private reference writing audit: {writing_audit}")
    typer.echo(f"Private review gallery: {gallery}")


@background_app.command("provider-status")
def background_provider_status() -> None:
    """Report configured background providers without displaying credentials."""
    root = find_project_root()
    client = BackgroundDiscovery(root)
    for provider in client.providers:
        typer.echo(f"{provider.name}: {'configured' if provider.available() else 'not configured'}")


@background_app.command("search")
def background_search(
    text: str = typer.Option(..., "--text", help="Short visual concept or provider search query."),
    media_type: str = typer.Option("photo", "--type", help="photo or video"),
    provider: str = typer.Option("pixabay", "--provider", help="Configured provider or local"),
    page: int = typer.Option(1, "--page", min=1, max=50),
    per_page: int = typer.Option(12, "--per-page", min=3, max=50),
) -> None:
    """Search one provider page or the private local background library."""
    root = find_project_root()
    if provider == "local":
        items = BackgroundDiscovery(root).local_search(text)
        typer.echo(json.dumps([item.to_dict() for item in items], ensure_ascii=False, indent=2))
        return
    try:
        request = BackgroundSearch(query=text, media_kind=media_type, page=page, per_page=per_page)  # type: ignore[arg-type]
        result = BackgroundDiscovery(root).search(request, provider_name=provider)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.echo(f"Background search failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(
        f"Provider: {result.provider}; candidates: {len(result.candidates)}; "
        f"provider total: {result.total_results}; page: {result.page}; cached: {result.cached}"
    )
    if result.rate_limit:
        typer.echo("Rate limits: " + json.dumps(result.rate_limit, sort_keys=True))
    for item in result.candidates:
        typer.echo(
            f"{item.asset_id} {item.media_kind} {item.width}x{item.height} "
            f"{item.license_name} {item.title!r} "
            f"{item.creator!r} {item.listing_url}"
        )


@background_app.command("discover")
def background_discover(
    content_id: str = typer.Option(
        "", "--content-id", help="Use a saved Phase 10 candidate locally."
    ),
    text: str = typer.Option("", "--text", help="Optional original text; it is not sent verbatim."),
    category: str = typer.Option("", "--category"),
    tone: str = typer.Option("", "--tone"),
    concept: str = typer.Option("", "--concept", help="Short visual interpretation, not a quote."),
    subject: str = typer.Option("", "--subject", help="Optional concrete visual subject."),
    essential_subject: Annotated[
        list[str] | None,
        typer.Option(
            "--require-subject",
            help="Required provider title/tag phrase; repeat for accepted alternatives.",
        ),
    ] = None,
    aesthetic_preference: Annotated[
        list[str] | None,
        typer.Option(
            "--aesthetic",
            help="Optional soft preference such as warm light or candid; repeatable.",
        ),
    ] = None,
    media_type: str = typer.Option("mixed", "--type", help="photo, video, or mixed"),
    provider_name: str | None = typer.Option(
        None, "--provider", help="pixabay or openverse (Openverse is photos only)."
    ),
    query_count: int = typer.Option(4, "--query-count", min=1, max=4),
    per_query: int | None = typer.Option(None, "--per-query", min=3, max=30),
    download_top: int = typer.Option(0, "--download-top", min=0, max=18),
) -> None:
    """Expand a creative brief locally, search sequentially, and optionally download top crops."""
    root = find_project_root()
    try:
        if content_id:
            content = ContentStore(root).get_candidate(content_id)
            if content is None:
                raise ValueError(f"Unknown Phase 10 candidate ID: {content_id}")
            if content.get("record_status") == "rejected":
                raise ValueError("A rejected Phase 10 candidate cannot be used for discovery.")
            text = str(content.get("display_text", ""))
            category = str(content.get("primary_category", category))
            tone = str(content.get("emotional_tone", tone))
            concept = str(content.get("creative_intent", concept))
        brief = BackgroundBrief(
            category=category,
            emotional_tone=tone,
            concept=concept,
            subject=subject,
            text=text,
            media_kind=media_type,  # type: ignore[arg-type]
            essential_subjects=tuple(essential_subject or ()),
            aesthetic_preferences=tuple(aesthetic_preference or ()),
        )
        queries = build_search_queries(brief, limit=query_count)
        discovery = BackgroundDiscovery(root)
        settings = load_background_settings(root)
        effective_per_query = per_query or settings.per_query_limit
        items = discovery.discover(
            brief,
            queries=queries,
            per_query=effective_per_query,
            provider_name=provider_name,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        typer.echo(f"Background discovery failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo("Local concepts: " + json.dumps(queries, ensure_ascii=False))
    typer.echo(f"Unique candidates: {len(items)}")
    for failure in discovery.last_failures:
        typer.echo(
            f"Search failure ({failure['media_kind']} / {failure['query']}): {failure['error']}",
            err=True,
        )
    for item in items:
        typer.echo(
            f"{item.asset_id} {item.media_kind} {item.width}x{item.height} "
            f"score={item.suitability_score:.3f} {item.listing_url}"
        )
    if download_top:
        selected = [
            item
            for item in items
            if item.suitability_score >= 0.3
            and int(item.technical.get("expected_portrait_crop_width", 0))
            >= settings.minimum_portrait_width
            and int(item.technical.get("expected_portrait_crop_height", 0))
            >= settings.minimum_portrait_height
        ][:download_top]
        library = BackgroundLibrary(root)
        selected_ids = {item.asset_id for item in selected}
        for item in items:
            crop_width = int(item.technical.get("expected_portrait_crop_width", 0))
            crop_height = int(item.technical.get("expected_portrait_crop_height", 0))
            if (
                item.suitability_score >= 0.3
                and (
                    crop_width < settings.minimum_portrait_width
                    or crop_height < settings.minimum_portrait_height
                )
                and item.asset_id not in selected_ids
            ):
                library.record_rejection(
                    item.asset_id,
                    item.query,
                    "Rejected before download: effective 9:16 crop "
                    f"{crop_width}x{crop_height} is below "
                    f"{settings.minimum_portrait_width}x{settings.minimum_portrait_height}.",
                )
        for candidate in selected:
            try:
                saved = download_candidate(root, candidate, library=library)
                typer.echo(f"Downloaded and validated {saved.asset_id}: {saved.file_path}")
            except BackgroundProviderError as exc:
                typer.echo(f"Provider download failure for {candidate.asset_id}: {exc}", err=True)
                if exc.status == 429:
                    break
            except (OSError, RuntimeError, ValueError) as exc:
                library.record_rejection(candidate.asset_id, candidate.query, str(exc))
                typer.echo(f"Rejected {candidate.asset_id}: {exc}", err=True)
    typer.echo("Rate-limit responses are recorded per search and are not blindly retried.")


@background_app.command("download")
def background_download(asset_id: str = typer.Argument(...)) -> None:
    """Download and technically validate one previously discovered candidate."""
    root = find_project_root()
    library = BackgroundLibrary(root)
    candidate = library.get(asset_id)
    if candidate is None:
        typer.echo(f"Unknown background candidate: {asset_id}", err=True)
        raise typer.Exit(code=2)
    try:
        result = download_candidate(root, candidate, library=library)
    except BackgroundProviderError as exc:
        typer.echo(f"Download failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    except (OSError, RuntimeError, ValueError) as exc:
        library.record_rejection(candidate.asset_id, candidate.query, str(exc))
        typer.echo(f"Download failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


@background_app.command("list")
def background_list(
    media_type: str | None = typer.Option(None, "--type", help="Filter by photo or video."),
) -> None:
    """List privately stored local background candidate records."""
    items = BackgroundLibrary(find_project_root()).list(media_kind=media_type)
    typer.echo(json.dumps([item.to_dict() for item in items], ensure_ascii=False, indent=2))


@background_app.command("review")
def background_review(
    asset_id: str = typer.Argument(...),
    accept: bool = typer.Option(False, "--accept"),
    reject: bool = typer.Option(False, "--reject"),
) -> None:
    """Record explicit human review; only accepted and technically valid assets become eligible."""
    if accept == reject:
        typer.echo("Choose exactly one of --accept or --reject.", err=True)
        raise typer.Exit(code=2)
    try:
        candidate = BackgroundLibrary(find_project_root()).mark_review(
            asset_id, "accepted" if accept else "rejected"
        )
    except (KeyError, OSError, ValueError) as exc:
        typer.echo(f"Could not review background: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    if reject:
        BackgroundLibrary(find_project_root()).record_rejection(
            candidate.asset_id, candidate.query, "Rejected during owner visual review."
        )
    typer.echo(
        f"{candidate.asset_id}: {candidate.review_status}; "
        f"production_eligible={candidate.production_eligible}"
    )


@background_app.command("record-use")
def background_record_use(
    asset_id: str = typer.Argument(...),
    reel_id: str = typer.Option(..., "--reel-id"),
    evaluation: bool = typer.Option(False, "--evaluation"),
) -> None:
    """Record actual asset use after an evaluation or completed Reel."""
    try:
        BackgroundLibrary(find_project_root()).record_usage(
            asset_id, reel_id, usage_type="evaluation" if evaluation else "final_reel"
        )
    except (KeyError, OSError, ValueError) as exc:
        typer.echo(f"Could not record background use: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    label = "evaluation" if evaluation else "final Reel"
    typer.echo(f"Recorded {asset_id} as {label} for {reel_id}.")


@background_app.command("usage")
def background_usage(asset_id: str | None = typer.Option(None, "--id")) -> None:
    """List background assets explicitly recorded as used."""
    result = BackgroundLibrary(find_project_root()).usage_history(asset_id)
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@background_app.command("gallery")
def background_gallery(
    open_browser: bool = typer.Option(True, "--open/--no-open"),
    include_search_results: bool = typer.Option(
        False, "--include-search-results", help="Include metadata-only search results."
    ),
    include: Annotated[
        list[str] | None,
        typer.Option("--include", help="Include only this downloaded candidate ID. Repeatable."),
    ] = None,
    exclude: Annotated[
        list[str] | None,
        typer.Option(
            "--exclude", help="Exclude a candidate ID from this review gallery. Repeatable."
        ),
    ] = None,
) -> None:
    """Generate and optionally open the private background discovery gallery."""
    root = find_project_root()
    library = BackgroundLibrary(root)
    candidates = library.list()
    if not include_search_results:
        candidates = [item for item in candidates if item.file_path]
    included = set(include or ())
    if included:
        candidates = [item for item in candidates if item.asset_id in included]
    excluded = set(exclude or ())
    candidates = [item for item in candidates if item.asset_id not in excluded]
    path = write_background_gallery(
        root,
        candidates,
        rejected=library.rejections(),
        provider_events=library.provider_events(),
    )
    typer.echo(f"Private gallery: {path}")
    if open_browser:
        try:
            import webbrowser

            webbrowser.open(path.resolve().as_uri())
        except OSError as exc:
            typer.echo(f"Could not open browser automatically: {exc}", err=True)


@typography_app.command("fonts")
def typography_fonts() -> None:
    """List bundled fonts, licenses and verified checksums."""
    try:
        result = FontCatalog(find_project_root()).list()
    except (OSError, FontLibraryError) as exc:
        typer.echo(f"Could not verify font library: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@typography_app.command("presets")
def typography_presets_command() -> None:
    """List flexible layout starting points; all values can be overridden."""
    typer.echo(json.dumps(typography_presets(), ensure_ascii=False, indent=2))


@typography_app.command("knowledge")
def typography_knowledge() -> None:
    """Read current generalized typography evidence from the private local knowledge base."""
    try:
        result = derive_typography_guidance(find_project_root())
    except (OSError, sqlite3.Error, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not read local typography guidance: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@typography_app.command("render")
def typography_render(
    text: str = _TYPOGRAPHY_TEXT_ARGUMENT,
    preset: str = _TYPOGRAPHY_PRESET_OPTION,
    output: Path | None = _TYPOGRAPHY_OUTPUT_OPTION,
    color: str = _TYPOGRAPHY_COLOR_OPTION,
) -> None:
    """Render a single transparent RGBA PNG overlay using local Edge."""
    root = find_project_root()
    destination = output or root / "references" / "reports" / "typography.png"
    try:
        spec = make_spec(text, preset, color=color)
        with TypographyRenderer(root) as renderer:
            result = renderer.render(spec, destination)
    except (OSError, ValueError, TypographyRenderError) as exc:
        typer.echo(f"Could not render typography: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["valid"]:
        raise typer.Exit(code=1)


@typography_app.command("validate")
def typography_validate(spec_file: Path = _TYPOGRAPHY_SPEC_ARGUMENT) -> None:
    """Validate a JSON typography spec and report script/font coverage."""
    try:
        spec = TypographySpec.from_json(spec_file.read_text(encoding="utf-8"))
        catalog = FontCatalog(find_project_root())
        result = [
            {
                "index": index,
                "font_family": block.font_family,
                "script": script_for(block.content),
                "coverage": catalog.coverage(block.font_family, block.content),
            }
            for index, block in enumerate(spec.blocks)
        ]
    except (OSError, TypographyValidationError, FontLibraryError) as exc:
        typer.echo(f"Invalid typography spec: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(
        json.dumps(
            {
                "valid": all(row["coverage"]["supported"] for row in result),
                "width": spec.width,
                "height": spec.height,
                "blocks": result,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


@typography_app.command("render-spec")
def typography_render_spec(
    spec_file: Path = _TYPOGRAPHY_SPEC_ARGUMENT,
    output: Path | None = _TYPOGRAPHY_RENDER_SPEC_OUTPUT_OPTION,
) -> None:
    """Render a full JSON spec, including custom placement and independent text blocks."""
    root = find_project_root()
    destination = output or root / "references" / "reports" / "typography-spec.png"
    try:
        spec = TypographySpec.from_json(spec_file.read_text(encoding="utf-8"))
        with TypographyRenderer(root) as renderer:
            result = renderer.render(spec, destination)
    except (OSError, ValueError, TypographyRenderError) as exc:
        typer.echo(f"Could not render typography spec: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["valid"]:
        raise typer.Exit(code=1)


@typography_app.command("gallery")
def typography_gallery(
    output: Path | None = _TYPOGRAPHY_GALLERY_OUTPUT_OPTION,
) -> None:
    """Render 18 original multilingual samples and local preview backgrounds."""
    try:
        result = run_gallery(find_project_root(), output)
    except (OSError, ValueError, TypographyRenderError) as exc:
        typer.echo(f"Could not build typography gallery: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    typer.echo(f"Visual gallery: {Path(result['output']) / 'index.html'}")
    if not result["all_rendered"]:
        raise typer.Exit(code=1)


@typography_app.command("refinement-gallery")
def typography_refinement_gallery(
    output: Path | None = _TYPOGRAPHY_REFINEMENT_OUTPUT_OPTION,
) -> None:
    """Create 18 size, alignment and placement examples with local-only photo crops."""
    try:
        result = run_refinement_gallery(find_project_root(), output)
    except (OSError, ValueError, TypographyRenderError) as exc:
        typer.echo(f"Could not build typography refinement gallery: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if result["valid_count"] != result["sample_count"]:
        raise typer.Exit(code=1)


@typography_app.command("final-gallery")
def typography_final_gallery(
    output: Path | None = _TYPOGRAPHY_FINAL_OUTPUT_OPTION,
) -> None:
    """Render the 24-composition Phase 4 final visual review gallery."""
    try:
        result = run_final_gallery(find_project_root(), output)
    except (OSError, ValueError, TypographyRenderError) as exc:
        typer.echo(f"Could not build final typography gallery: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    typer.echo(f"Visual gallery: {Path(result['output']) / 'index.html'}")
    if result["valid_count"] != result["sample_count"]:
        raise typer.Exit(code=1)


@typography_app.command("benchmark")
def typography_benchmark(
    repetitions: int = typer.Option(18, "--repetitions", min=1, max=100),
) -> None:
    """Measure a cold render and repeated warm renders in local Edge."""
    try:
        result = run_benchmark(find_project_root(), repetitions)
    except (OSError, ValueError, TypographyRenderError) as exc:
        typer.echo(f"Could not benchmark typography: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["valid"]:
        raise typer.Exit(code=1)


def _static_spec(path: Path) -> ReelRenderSpec:
    spec = ReelRenderSpec.from_json(path.read_text(encoding="utf-8"))
    base = path.resolve().parent
    source = spec.source if spec.source.is_absolute() else base / spec.source
    output = spec.output if spec.output.is_absolute() else base / spec.output
    overlay = spec.overlay
    if overlay is not None and not overlay.is_absolute():
        overlay = base / overlay
    return ReelRenderSpec(
        **{**spec.__dict__, "source": source, "output": output, "overlay": overlay}
    )


def _video_spec(path: Path) -> VideoRenderSpec:
    spec = VideoRenderSpec.from_json(path.read_text(encoding="utf-8"))
    base = path.resolve().parent
    source = spec.source if spec.source.is_absolute() else base / spec.source
    output = spec.output if spec.output.is_absolute() else base / spec.output
    overlay = spec.overlay
    if overlay is not None and not overlay.is_absolute():
        overlay = base / overlay
    return VideoRenderSpec(
        **{**spec.__dict__, "source": source, "output": output, "overlay": overlay}
    )


def _composition_spec(path: Path) -> CompositionSpec:
    spec = CompositionSpec.from_json(path.read_text(encoding="utf-8"))
    base = path.resolve().parent
    source = spec.source if spec.source.is_absolute() else base / spec.source
    output = spec.output if spec.output.is_absolute() else base / spec.output
    diagnostics_dir = spec.diagnostics_dir
    if diagnostics_dir is not None and not diagnostics_dir.is_absolute():
        diagnostics_dir = base / diagnostics_dir
    return CompositionSpec(
        **{
            **spec.__dict__,
            "source": source,
            "output": output,
            "diagnostics_dir": diagnostics_dir,
        }
    )


@compose_app.command("plan")
def composition_plan(spec_file: Path = _STATIC_SPEC_ARGUMENT) -> None:
    """Analyze a transformed photo/video and print measured composition candidates."""
    try:
        spec = _composition_spec(spec_file)
        with CompositionEngine(find_project_root()) as engine:
            plan = engine.plan(spec)
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Could not plan composition: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(plan, ensure_ascii=False, indent=2))
    if not plan["feasible_candidate_count"]:
        raise typer.Exit(code=1)


@compose_app.command("render")
def composition_render(spec_file: Path = _STATIC_SPEC_ARGUMENT) -> None:
    """Select a measured layout and render with the existing photo or video engine."""
    try:
        spec = _composition_spec(spec_file)
        with CompositionEngine(find_project_root()) as engine:
            result = engine.render(spec)
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Could not render composed Reel: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@render_app.command("reel")
def unified_reel_render(spec_file: Path = _STATIC_SPEC_ARGUMENT) -> None:
    """Render photos, animated photos or moving footage through one interface."""
    try:
        spec = _composition_spec(spec_file)
        with ReelRenderer(find_project_root()) as renderer:
            result = renderer.render(spec)
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Could not render Reel: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@video_app.command("inspect")
def video_inspect(source: Path = _STATIC_INSPECT_ARGUMENT) -> None:
    """Inspect video streams, display metadata and technical source-quality limits."""
    try:
        metadata = inspect_video(source)
    except (OSError, MovingVideoError, MediaToolError) as exc:
        typer.echo(f"Could not inspect source video: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(metadata, ensure_ascii=False, indent=2))


@video_app.command("render")
def video_render(spec_file: Path = _STATIC_SPEC_ARGUMENT) -> None:
    """Render a silent MP4 from moving footage and an optional stationary RGBA overlay."""
    try:
        result = MovingBackgroundRenderer().render(_video_spec(spec_file))
    except (
        OSError,
        VideoRenderSpecError,
        MovingVideoError,
        MediaToolError,
        VideoValidationError,
    ) as exc:
        typer.echo(f"Could not render moving-background Reel: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@video_app.command("benchmark")
def video_benchmark(output: Path | None = _VIDEO_BENCHMARK_OUTPUT_OPTION) -> None:
    """Measure synthetic portrait/landscape, speed, grade and loop render workloads."""
    try:
        result = run_video_benchmark(find_project_root(), output)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.echo(f"Could not benchmark moving-background renderer: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@static_app.command("inspect")
def static_inspect(source: Path = _STATIC_INSPECT_ARGUMENT) -> None:
    """Inspect a JPEG, PNG or WebP photograph without changing it."""
    try:
        metadata = inspect_photo(source)
    except ImagePreparationError as exc:
        typer.echo(f"Could not inspect photograph: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(metadata.__dict__, ensure_ascii=False, indent=2))


@static_app.command("knowledge")
def static_knowledge(limit: int = typer.Option(60, min=1, max=200)) -> None:
    """Read generalized local background, aesthetic, composition and motion evidence."""
    try:
        result = background_guidance(find_project_root(), limit=limit)
    except (OSError, sqlite3.Error) as exc:
        typer.echo(f"Could not read background guidance: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@static_app.command("render")
def static_render(spec_file: Path = _STATIC_SPEC_ARGUMENT) -> None:
    """Render an MP4 from a structured local photo-and-typography specification."""
    try:
        result = PhotoReelRenderer().render(_static_spec(spec_file))
    except (OSError, RenderingSpecError, ReelRenderError, MediaToolError) as exc:
        typer.echo(f"Could not render photograph Reel: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@static_app.command("validate")
def static_validate(spec_file: Path = _STATIC_SPEC_ARGUMENT) -> None:
    """Probe and decode a rendered MP4; compare frames for static or animated behavior."""
    try:
        spec = _static_spec(spec_file)
        result = validate_video(spec.output, spec, resolve_media_tools())
    except (OSError, RenderingSpecError, MediaToolError, VideoValidationError) as exc:
        typer.echo(f"Video validation failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@static_app.command("gallery")
def static_gallery(output: Path | None = _STATIC_GALLERY_OUTPUT_OPTION) -> None:
    """Encode 12 private local evaluation Reels and build a playable review gallery."""
    try:
        result = run_static_gallery(find_project_root(), output)
    except (OSError, ValueError, ReelRenderError, MediaToolError) as exc:
        typer.echo(f"Could not build photograph Reel gallery: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    typer.echo(f"Playable local gallery: {Path(result['output']) / 'index.html'}")
    if result["valid_count"] != result["sample_count"]:
        raise typer.Exit(code=1)


@static_app.command("quality-gallery")
def static_quality_gallery(output: Path | None = _STATIC_QUALITY_GALLERY_OUTPUT_OPTION) -> None:
    """Render licensed photographs and compare source, crop, motion and encoding quality."""
    try:
        result = run_quality_refinement(find_project_root(), output)
    except (OSError, ValueError, ReelRenderError, MediaToolError) as exc:
        typer.echo(f"Could not build photo quality gallery: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    typer.echo(f"Playable local gallery: {Path(result['output']) / 'index.html'}")
    if result["valid_count"] != result["sample_count"]:
        raise typer.Exit(code=1)


@static_app.command("benchmark")
def static_benchmark(gallery: Path = _STATIC_BENCHMARK_GALLERY_OPTION) -> None:
    """Summarize measured video size and encode throughput from an actual local gallery."""
    summary_file = gallery / "gallery.json"
    try:
        report = json.loads(summary_file.read_text(encoding="utf-8"))
        samples = report["samples"]
        result = {
            "sample_count": len(samples),
            "total_elapsed_seconds": report["elapsed_seconds"],
            "total_video_bytes": sum(item["validation"]["file_size_bytes"] for item in samples),
            "mean_encode_seconds": round(
                sum(item["measurements"]["encode_seconds"] for item in samples) / len(samples), 3
            ),
            "mean_video_bytes": round(
                sum(item["validation"]["file_size_bytes"] for item in samples) / len(samples)
            ),
            "encoder_presets": sorted({item["measurements"]["encoder_preset"] for item in samples}),
            "source_use": report["source_use"],
        }
    except (OSError, KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        typer.echo(f"Could not read actual gallery measurements: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@reference_app.command("scan")
def references_scan() -> None:
    """Discover, validate and register local reference images and videos."""
    root = find_project_root()
    try:
        summary = scan_references(root)
    except (OSError, sqlite3.Error, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not scan references: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Discovered files: {summary.discovered_count}")
    typer.echo(f"Unique references: {summary.unique_count}")
    typer.echo(f"Exact duplicates: {summary.duplicate_count}")
    typer.echo(f"New references: {summary.new_count}")
    typer.echo(f"Unchanged references: {summary.unchanged_count}")
    typer.echo(f"Modified paths: {summary.modified_count}")
    typer.echo(f"Failed files: {summary.failed_count}")
    if not summary.discovered_count:
        typer.echo(
            "No supported reference media found. Add files under "
            "references/images or references/videos."
        )
    if summary.unsupported:
        typer.echo("Unsupported files:")
        for path in summary.unsupported:
            typer.echo(f"- {path}")
    if summary.issues:
        typer.echo("Per-file errors:", err=True)
        for issue in summary.issues:
            typer.echo(f"- {issue.relative_path}: {issue.message}", err=True)
    if summary.failed_count:
        raise typer.Exit(code=1)


@reference_app.command("list")
def references_list(
    include_missing: bool = typer.Option(
        False, "--include-missing", help="Include references whose source files are missing."
    ),
) -> None:
    """List registered references and duplicate file locations."""
    root = find_project_root()
    try:
        records = list_reference_records(root, include_missing=include_missing)
    except (OSError, sqlite3.Error, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not read the reference inventory: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if not records:
        typer.echo("No references are registered. Run `reel references scan` after adding media.")
        return
    for record in records:
        paths = (record["paths"] or "").splitlines()
        typer.echo(
            f"{record['reference_id']}  {record['media_type']}  "
            f"{record['inventory_status']}  copies={record['copies'] or 0}"
        )
        for path in paths:
            typer.echo(f"  {path}")
        if record["last_error"]:
            typer.echo(f"  Error: {record['last_error']}")


@reference_app.command("inspect")
def references_inspect(
    reference_id: str = typer.Argument(
        ..., help="Stable reference identifier from `references list`."
    ),
) -> None:
    """Display locally stored technical observations for one reference."""
    root = find_project_root()
    try:
        record = get_reference_record(root, reference_id)
    except (OSError, sqlite3.Error, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not inspect reference: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if record is None:
        typer.echo(f"Reference not found: {reference_id}", err=True)
        raise typer.Exit(code=1)
    typer.echo(json.dumps(record, ensure_ascii=False, indent=2))


@reference_app.command("analyze")
def references_analyze(
    reference_ids: list[str] | None = _REFERENCE_IDS_OPTION,
    limit: int | None = typer.Option(None, "--limit", min=1, help="Maximum references to analyze."),
    force: bool = typer.Option(
        False, "--force", help="Recompute even when cached analysis is current."
    ),
    max_frames: int = typer.Option(
        5, "--max-frames", min=1, max=12, help="Maximum representative frames per video."
    ),
) -> None:
    """Measure local visual properties and representative video-frame differences."""
    root = find_project_root()
    try:
        summary = analyze_references(
            root,
            reference_ids=tuple(reference_ids) if reference_ids is not None else None,
            limit=limit,
            force=force,
            max_frames=max_frames,
        )
    except (
        OSError,
        ValueError,
        sqlite3.Error,
        ReferenceAnalysisError,
        ReferenceDatabaseError,
    ) as exc:
        typer.echo(f"Could not analyze references: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Attempted: {summary.attempted_count}")
    typer.echo(f"Completed: {summary.completed_count}")
    typer.echo(f"Skipped (current): {summary.skipped_count}")
    typer.echo(f"Failed: {summary.failed_count}")
    for issue in summary.issues:
        typer.echo(f"- {issue.relative_path}: {issue.message}", err=True)
    if summary.failed_count:
        raise typer.Exit(code=1)


@reference_app.command("annotate")
def references_annotate(
    reference_id: str = typer.Argument(..., help="Identifier from `references list`."),
    data: str = typer.Option(..., "--data", help="Manual annotation fields as a JSON object."),
) -> None:
    """Save explicit human annotations without calling an AI provider."""
    root = find_project_root()
    try:
        values = json.loads(data)
        result = annotate_reference(root, reference_id, values)
    except json.JSONDecodeError as exc:
        typer.echo(f"Annotation data is not valid JSON: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    except (OSError, sqlite3.Error, AnnotationValidationError, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not save annotations: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@reference_app.command("report")
def references_report(
    report_format: str = typer.Option(
        "html", "--format", case_sensitive=False, help="Output format: html or json."
    ),
    output: Path | None = _REPORT_OUTPUT_OPTION,
) -> None:
    """Write a local-only JSON or HTML report under references/reports."""
    normalized_format = report_format.lower()
    if normalized_format not in {"html", "json"}:
        typer.echo("Report format must be html or json.", err=True)
        raise typer.Exit(code=2)
    selected_format: ReportFormat = "html" if normalized_format == "html" else "json"
    root = find_project_root()
    try:
        destination = write_reference_report(
            root,
            report_format=selected_format,
            output=output,
        )
    except (OSError, sqlite3.Error, ReferenceReportError, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not write reference report: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Local report written: {destination}")


@reference_app.command("semantic")
def references_semantic(
    provider: str = typer.Option(
        "gemini", "--provider", help="Provider: Gemini (default), Groq or local Ollama."
    ),
    model: str | None = typer.Option(None, "--model", help="Optional provider model override."),
    reference_ids: list[str] | None = _REFERENCE_IDS_OPTION,
    limit: int | None = typer.Option(
        None, "--limit", min=1, help="Maximum references for this run."
    ),
    daily_budget: int = typer.Option(
        10,
        "--daily-budget",
        min=1,
        help="Local request cap per Google quota day (midnight Pacific).",
    ),
    resume: bool = typer.Option(
        True, "--resume/--no-resume", help="Retry failed references when resuming."
    ),
    pilot: bool = typer.Option(
        False,
        "--pilot",
        help="Select a balanced 10-reference pilot and write a private HTML report.",
    ),
    allow_external_media: bool = typer.Option(
        False,
        "--allow-external-media",
        help=(
            "Explicitly permit sending private reference images/frames to an external provider "
            "for this run."
        ),
    ),
) -> None:
    """Analyze references semantically with a local or explicitly approved provider."""
    normalized_provider = provider.lower()
    if normalized_provider == "groq":
        try:
            analyzer = GroqSemanticAnalyzer(model=model or DEFAULT_GROQ_MODEL)
        except SemanticProviderError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(code=1) from exc
    elif normalized_provider == "gemini":
        try:
            analyzer = GeminiSemanticAnalyzer(model=model or DEFAULT_GEMINI_MODEL)
        except SemanticProviderError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(code=1) from exc
    elif normalized_provider == "ollama":
        analyzer = OllamaSemanticAnalyzer(model=model or DEFAULT_OLLAMA_MODEL)
    else:
        typer.echo("Provider must be 'gemini', 'groq' or 'ollama'.", err=True)
        raise typer.Exit(code=2)
    root = find_project_root()
    try:
        summary = run_semantic_analysis(
            root,
            analyzer,
            reference_ids=tuple(reference_ids) if reference_ids is not None else None,
            limit=limit,
            daily_request_budget=daily_budget,
            resume=resume,
            allow_external_media=allow_external_media,
            pilot=pilot,
        )
    except (OSError, sqlite3.Error, ValueError, SemanticProviderError) as exc:
        typer.echo(f"Could not run semantic analysis: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Attempted: {summary.attempted_count}")
    typer.echo(f"Completed: {summary.completed_count}")
    typer.echo(f"Partial: {summary.partial_count}")
    typer.echo(f"Cached: {summary.cached_count}")
    typer.echo(f"Failed: {summary.failed_count}")
    typer.echo(f"Provider quota exhausted: {'yes' if summary.quota_exhausted else 'no'}")
    typer.echo(
        f"Local request budget reached: {'yes' if summary.request_budget_exhausted else 'no'}"
    )
    for error in summary.errors:
        typer.echo(error, err=True)
    if pilot:
        typer.echo(
            f"Private pilot report: {root / 'references' / 'reports' / 'semantic-pilot.html'}"
        )


@reference_app.command("semantic-status")
def references_semantic_status() -> None:
    """Show local semantic analysis coverage and provider request counts."""
    root = find_project_root()
    try:
        status = get_semantic_status(root)
    except (OSError, sqlite3.Error, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not read semantic analysis status: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(status, ensure_ascii=False, indent=2))


@reference_app.command("semantic-report")
def references_semantic_report() -> None:
    """Write a private local HTML report with previews and semantic observations."""
    root = find_project_root()
    try:
        destination = write_semantic_report(root)
    except (OSError, sqlite3.Error, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not write semantic report: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Private semantic report written: {destination}")


@knowledge_app.command("build")
def knowledge_build(
    force: bool = typer.Option(
        False, "--force", help="Rebuild even when source inputs are unchanged."
    ),
) -> None:
    """Aggregate current local semantic records into an atomic knowledge snapshot."""
    try:
        result = build_knowledge(find_project_root(), force=force)
    except (OSError, sqlite3.Error, KnowledgeError, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not build creative knowledge: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@knowledge_app.command("status")
def knowledge_status_command() -> None:
    """Show aggregate knowledge build coverage without exposing reference content."""
    from reelstudio.references.database import connect_database

    connection = connect_database(find_project_root())
    try:
        typer.echo(json.dumps(knowledge_status(connection), ensure_ascii=False, indent=2))
    finally:
        connection.close()


@knowledge_app.command("profiles")
def knowledge_profiles(
    limit: int = typer.Option(25, "--limit", min=1, max=150),
) -> None:
    """List recurring evidence-backed creative profiles."""
    try:
        typer.echo(
            json.dumps(
                list_profiles(find_project_root(), limit=limit), ensure_ascii=False, indent=2
            )
        )
    except (OSError, sqlite3.Error, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not list creative profiles: {exc}", err=True)
        raise typer.Exit(code=1) from exc


@knowledge_app.command("inspect")
def knowledge_inspect(
    profile_id: str = typer.Argument(..., help="Profile ID from knowledge profiles."),
) -> None:
    """Inspect one profile, its supporting features, evidence level and limits."""
    try:
        profile = inspect_profile(find_project_root(), profile_id)
    except (OSError, sqlite3.Error, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not inspect creative profile: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if profile is None:
        typer.echo("Profile not found.", err=True)
        raise typer.Exit(code=1)
    typer.echo(json.dumps(profile, ensure_ascii=False, indent=2))


@knowledge_app.command("query")
def knowledge_query(
    category: str | None = typer.Option(None, "--category"),
    emotion: str | None = typer.Option(None, "--emotion"),
    language: str | None = typer.Option(None, "--language"),
    aesthetic: str | None = typer.Option(None, "--aesthetic"),
    background: str | None = typer.Option(None, "--background"),
    typography: str | None = typer.Option(None, "--typography"),
    composition: str | None = typer.Option(None, "--composition"),
    motion: str | None = typer.Option(None, "--motion"),
    limit: int = typer.Option(10, "--limit", min=1, max=50),
) -> None:
    """Retrieve and explain profiles matching any combination of creative traits."""
    filters = {
        key: value
        for key, value in {
            "category": category,
            "emotion": emotion,
            "language": language,
            "aesthetic": aesthetic,
            "background": background,
            "typography": typography,
            "composition": composition,
            "motion": motion,
        }.items()
        if value
    }
    if not filters:
        typer.echo("Provide at least one filter such as --emotion or --category.", err=True)
        raise typer.Exit(code=2)
    try:
        result = query_knowledge(find_project_root(), filters, limit=limit)
    except (OSError, sqlite3.Error, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not query creative knowledge: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@knowledge_app.command("report")
def knowledge_report() -> None:
    """Benchmark, validate and write private local Phase 3 completion reports."""
    try:
        benchmark, report_json = run_benchmarks_and_write_report(find_project_root())
    except (OSError, sqlite3.Error, KnowledgeError, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not write creative knowledge report: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    destination = find_project_root() / "references" / "reports" / "creative-knowledge.html"
    typer.echo(f"Private local report written: {destination}")
    typer.echo(f"Consolidated validation and benchmark report: {report_json}")
    validation_passed = (
        benchmark["source_audit"]["valid"] and benchmark["knowledge_validation"]["valid"]
    )
    typer.echo(f"Corpus validation: {'passed' if validation_passed else 'failed'}")
    if not validation_passed:
        raise typer.Exit(code=1)


@knowledge_app.command("validate")
def knowledge_validate() -> None:
    """Check snapshot consistency and source fingerprint without exposing source data."""
    try:
        root = find_project_root()
        result = {
            "knowledge": validate_knowledge(root),
            "source_corpus": validate_source_corpus(root),
        }
        result["valid"] = result["knowledge"]["valid"] and result["source_corpus"]["valid"]
    except (OSError, sqlite3.Error, KnowledgeError, ReferenceDatabaseError) as exc:
        typer.echo(f"Could not validate creative knowledge: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["valid"]:
        raise typer.Exit(code=1)


def _tool_status(name: str) -> str:
    path = shutil.which(name)
    return f"available ({path})" if path else "missing"


def _package_version(module_name: str) -> str:
    import importlib.metadata

    distribution = {"yaml": "PyYAML"}.get(module_name, module_name)
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _directory_accessible(directory: Path) -> bool:
    try:
        ensure_project_directories(directory.parent)
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".reelstudio_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return os.access(directory, os.W_OK)
    except OSError:
        return False


@direction_app.command("create")
def direction_create(
    candidate_id: str,
    output: Path = _DIRECTION_OUTPUT_OPTION,
    mode: str | None = typer.Option(None, help="static_photo, animated_photo, or moving_footage"),
    asset_id: str | None = typer.Option(None, help="Optional exact local asset ID."),
    evaluation: bool = typer.Option(False, help="Allow private evaluation-only assets."),
) -> None:
    """Create an explainable local brief from an accepted saved Phase 10 candidate."""
    try:
        brief = CreativeDirectionEngine(find_project_root()).create_brief(
            candidate_id, mode=mode, asset_id=asset_id, evaluation_mode=evaluation
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(brief.to_json(), encoding="utf-8")
    except (OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Could not create creative brief: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(str(output.resolve()))


@direction_app.command("render")
def direction_render(brief_file: Path, output: Path) -> None:
    """Render a saved brief using the Phase 5–7 renderer pipeline."""
    try:
        from reelstudio.direction.models import CreativeBrief

        brief = CreativeBrief.from_json(brief_file.read_text(encoding="utf-8"))
        request = composition_request(brief, output, overwrite=True)
        with ReelRenderer(find_project_root()) as renderer:
            result = renderer.render(request)
    except (OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Could not render directed Reel: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("valid", True):
        raise typer.Exit(code=1)


@direction_app.command("inspect")
def direction_inspect(brief_file: Path) -> None:
    """Print a validated creative brief and its recorded decision inputs."""
    try:
        from reelstudio.direction.models import CreativeBrief

        brief = CreativeBrief.from_json(brief_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        typer.echo(f"Could not inspect creative brief: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(brief.to_json())


@direction_app.command("validate")
def direction_validate(brief_file: Path) -> None:
    """Check brief structure, local source presence and production-use boundary."""
    try:
        from reelstudio.direction.models import CreativeBrief

        brief = CreativeBrief.from_json(brief_file.read_text(encoding="utf-8"))
        source = Path(brief.background.source_path)
        result = {
            "valid": source.is_file(),
            "brief_id": brief.brief_id,
            "asset_id": brief.background.asset_id,
            "source_exists": source.is_file(),
            "evaluation_only": brief.background.evaluation_only,
            "production_eligible": brief.background.production_eligible,
            "production_ready": (
                brief.background.production_eligible and not brief.background.evaluation_only
            ),
        }
    except (OSError, ValueError) as exc:
        typer.echo(f"Could not validate creative brief: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["valid"]:
        raise typer.Exit(code=1)


@direction_app.command("gallery")
def direction_gallery() -> None:
    """Render the private nine-example Phase 12 visual review gallery."""
    try:
        index = run_phase12_gallery(find_project_root())
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        typer.echo(f"Could not create creative-direction gallery: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(str(index))


@research_app.command("sources")
def research_sources() -> None:
    """List supported public sources and their evidence limits."""
    root = find_project_root()
    engine = ResearchEngine(root)
    typer.echo(json.dumps(engine.sources(), ensure_ascii=False, indent=2))


@research_app.command("tavily-run")
def research_tavily_run(
    max_queries: int = typer.Option(4, min=1, max=10),
    open_report: bool = typer.Option(True, "--open/--no-open"),
) -> None:
    """Run a small basic-search-only Tavily discovery batch."""
    root = find_project_root()
    try:
        engine = ResearchEngine(root)
        result = engine.run_tavily(max_queries=max_queries)
        report = write_phase14_report(root)
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        typer.echo(f"Tavily research run failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    typer.echo(f"Private Phase 14 review: {report}")
    if open_report:
        webbrowser.open(report.as_uri())
    if result.status == "failed":
        raise typer.Exit(code=1)


@trends_app.command("analyze")
def research_trends_analyze() -> None:
    """Analyze current, unexpired permitted-source evidence without external inference."""
    try:
        state = ResearchEngine(find_project_root()).trend_state()
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        typer.echo(f"Trend analysis failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(state["signals"], ensure_ascii=False, indent=2))


@trends_app.command("memory")
def research_trends_memory() -> None:
    """Inspect persisted permitted-source trend memory and local search usage."""
    try:
        state = ResearchEngine(find_project_root()).trend_state()
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        typer.echo(f"Trend memory could not be read: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps({"memory": state["memory"], "usage": state["usage"]}, indent=2))


@trends_app.command("recommend")
def research_trends_recommend() -> None:
    """Print evidence-aware creative briefs from current eligible signals."""
    try:
        state = ResearchEngine(find_project_root()).trend_state()
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        typer.echo(f"Recommendations could not be generated: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(state["recommendations"], ensure_ascii=False, indent=2))


@trends_app.command("report")
def research_trends_report(
    open_report: bool = typer.Option(True, "--open/--no-open"),
) -> None:
    """Generate the consolidated private Phase 14 review page."""
    try:
        report = write_phase14_report(find_project_root())
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        typer.echo(f"Phase 14 report could not be generated: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(str(report))
    if open_report:
        webbrowser.open(report.as_uri())


@research_watchlist_app.command("list")
def research_watchlist_list() -> None:
    """List local creator candidates and qualification status."""
    values = CreatorWatchlist(find_project_root()).list()
    typer.echo(json.dumps(values, ensure_ascii=False, indent=2))


@research_watchlist_app.command("seed")
def research_watchlist_seed() -> None:
    """Add attributed public-editorial candidates for live qualification."""
    added = CreatorWatchlist(find_project_root()).seed_candidates()
    typer.echo(
        json.dumps(
            {"added_candidates": len(added), "candidates": added}, ensure_ascii=False, indent=2
        )
    )


@music_app.command("status")
def music_status() -> None:
    """Show local music guidance and available evidence without contacting a provider."""
    root = find_project_root()
    store = MusicStore(root)
    typer.echo(
        json.dumps(
            {
                "engine": "local creative compatibility",
                "metadata_catalog": "Apple iTunes Search API; bounded on-demand metadata only",
                "track_library": store.track_status(),
                "current_popularity": "unknown",
                "instagram_catalog_availability": "unknown",
                "historical_music_traits": "not verified for this local installation",
                "recommendation_count": len(store.recent(100)),
                "feedback": store.feedback_counts(),
                "audio_download_or_embedding": "not supported",
            },
            indent=2,
        )
    )


@music_app.command("recommend")
def music_recommend(candidate_id: str) -> None:
    """Recommend up to three music directions for a saved usable content candidate."""
    root = find_project_root()
    item = ContentStore(root).get_candidate(candidate_id)
    if item is None or item.get("record_status") != "usable":
        typer.echo("Usable saved candidate was not found.", err=True)
        raise typer.Exit(code=2)
    _save_music_recommendation(MusicContext.from_candidate(item), root)


@music_app.command("brief")
def music_recommend_brief(path: Path) -> None:
    """Recommend music directions for an existing saved creative brief JSON file."""
    from reelstudio.direction.models import CreativeBrief

    try:
        brief = CreativeBrief.from_json(path.read_text(encoding="utf-8"))
        context = MusicContext.from_brief(brief)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        typer.echo(f"Creative brief could not be used for music recommendations: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    _save_music_recommendation(context, find_project_root())


def _save_music_recommendation(context: MusicContext, root: Path) -> None:
    store = MusicStore(root)
    recommendation = MusicRecommendationEngine().recommend(
        context,
        preferences=store.preferences(),
        recent_styles=store.recent_primary_styles(),
        tracks=tuple(store.tracks(curated_only=True)),
        recent_track_ids=tuple(
            dict.fromkeys((*store.recent_track_ids(), *store.recently_selected_track_ids()))
        ),
    )
    store.save_recommendation(recommendation)
    typer.echo(json.dumps(recommendation.to_dict(), ensure_ascii=False, indent=2))


@music_app.command("catalog-search")
def music_catalog_search(term: str, limit: int = typer.Option(20, min=1, max=50)) -> None:
    """Search the Apple India Store for song identity metadata and save parsed fields locally."""
    store = MusicStore(find_project_root())
    try:
        delay = store.reserve_catalog_request()
        if delay:
            time.sleep(delay)
        tracks = AppleSearchCatalog().search(term, limit=limit)
        saved = store.save_tracks(tracks)
    except (CatalogError, OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Metadata search unavailable: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps({"received": len(tracks), "saved": saved, "editorially_curated": 0}))


@music_app.command("curate-track")
def music_curate_track(
    track_id: str,
    categories: str = typer.Option(..., help="Comma-separated creative categories."),
    moods: str = typer.Option(..., help="Comma-separated editorial mood labels."),
    energy: str = typer.Option("moderate"),
    tempo: str = typer.Option("steady"),
    vocal: str = typer.Option("lyrics_optional"),
    rationale: str = typer.Option(...),
    confidence: float = typer.Option(0.65, min=0, max=1),
) -> None:
    """Add local, subjective suitability tags to a verified track identity."""
    try:
        if not 10 <= len(rationale) <= 400:
            raise ValueError("Rationale must contain 10–400 characters.")
        track = MusicStore(find_project_root()).curate_track(
            track_id,
            category_tags=tuple(part.strip() for part in categories.split(",") if part.strip()),
            mood_tags=tuple(part.strip() for part in moods.split(",") if part.strip()),
            energy=energy,
            tempo=tempo,
            vocal_preference=vocal,
            editorial_note=rationale,
            editorial_confidence=confidence,
        )
    except (KeyError, TypeError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Track editorial tagging failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(track.to_dict(), ensure_ascii=False, indent=2))


@music_app.command("recent")
def music_recent(limit: int = typer.Option(10, min=1, max=100)) -> None:
    """List recent local recommendations."""
    typer.echo(
        json.dumps(MusicStore(find_project_root()).recent(limit), ensure_ascii=False, indent=2)
    )


@music_app.command("show")
def music_show(recommendation_id: str) -> None:
    """Inspect saved recommendation evidence and rationale."""
    item = MusicStore(find_project_root()).get_recommendation(recommendation_id)
    if item is None:
        typer.echo("Recommendation was not found.", err=True)
        raise typer.Exit(code=2)
    typer.echo(json.dumps(item, ensure_ascii=False, indent=2))


@music_app.command("preferences")
def music_preferences() -> None:
    """Show saved owner music preferences."""
    typer.echo(
        json.dumps(
            asdict(MusicStore(find_project_root()).preferences()), ensure_ascii=False, indent=2
        )
    )


@music_app.command("set-preferences")
def music_set_preferences(
    moods: str = typer.Option("", help="Comma-separated preferred mood words."),
    voice: str | None = typer.Option(
        None, help="instrumental, soft_vocals, lyrics_optional, or playful_vocals"
    ),
    avoid: str = typer.Option("", help="Comma-separated direction labels to avoid."),
    favorite_title: str | None = typer.Option(None),
    favorite_artist: str | None = typer.Option(None),
) -> None:
    """Save bounded local preference labels; no external request is made."""
    if voice not in {None, "instrumental", "soft_vocals", "lyrics_optional", "playful_vocals"}:
        typer.echo("Unsupported voice preference.", err=True)
        raise typer.Exit(code=2)
    if bool(favorite_title) != bool(favorite_artist):
        typer.echo("Favorite title and artist must be supplied together.", err=True)
        raise typer.Exit(code=2)
    preferences = OwnerMusicPreferences(
        preferred_moods=tuple(part.strip() for part in moods.split(",") if part.strip()),
        preferred_voice=voice,
        avoid_styles=tuple(part.strip() for part in avoid.split(",") if part.strip()),
        favorites=(
            ({"title": favorite_title.strip(), "artist": favorite_artist.strip()},)
            if favorite_title and favorite_artist
            else ()
        ),
    )
    if any(len(value) > 48 for value in (*preferences.preferred_moods, *preferences.avoid_styles)):
        typer.echo("Each preference label must be 48 characters or fewer.", err=True)
        raise typer.Exit(code=2)
    if any(len(value) > 200 for favorite in preferences.favorites for value in favorite.values()):
        typer.echo("Favorite title or artist is too long.", err=True)
        raise typer.Exit(code=2)
    MusicStore(find_project_root()).set_preferences(preferences)
    typer.echo("Music preferences saved locally.")


@music_app.command("feedback")
def music_feedback(
    recommendation_id: str,
    option_id: str,
    decision: str,
    note: str = typer.Option(""),
) -> None:
    """Record whether a direction was selected or rejected."""
    try:
        MusicStore(find_project_root()).record_feedback(
            recommendation_id, option_id, decision, note
        )
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    typer.echo("Music feedback saved locally.")


@music_app.command("gallery")
def music_gallery(open_report: bool = typer.Option(True, "--open/--no-open")) -> None:
    """Generate and optionally open the private Phase 15 review gallery."""
    try:
        report = write_phase15_gallery(find_project_root())
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        typer.echo(f"Music review gallery could not be generated: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(str(report))
    if open_report:
        webbrowser.open(report.as_uri())


@originality_app.command("status")
def originality_status() -> None:
    """Show local fingerprint and lifecycle counts."""
    memory = CreativeMemory(find_project_root())
    typer.echo(
        json.dumps(
            {
                "states": memory.counts(),
                "history_default": "last 30 selected/exported/published",
                "scope": "local heuristic; no global uniqueness or rights claim",
            },
            indent=2,
        )
    )


@originality_app.command("candidate")
def originality_candidate(candidate_id: str) -> None:
    """Evaluate a saved Phase 10 candidate against bounded local creative history."""
    root = find_project_root()
    record = ContentStore(root).get_candidate(candidate_id)
    if record is None:
        typer.echo("Saved candidate was not found.", err=True)
        raise typer.Exit(code=2)
    if record.get("record_status") == "rejected":
        typer.echo("Rejected content cannot be evaluated as production-ready.", err=True)
        raise typer.Exit(code=2)
    memory = CreativeMemory(root)
    try:
        saved_brief = find_saved_brief(root, candidate_id)
        fingerprint = (
            fingerprint_from_saved_brief(saved_brief)
            if saved_brief is not None
            else fingerprint_from_record(record)
        )
        memory.save_fingerprint(fingerprint)
        history = memory.recent_all(limit=100)
        result = OriginalityEngine().evaluate(
            fingerprint, history, reference_text_hashes=load_reference_text_hashes(root)
        )
        memory.save_evaluation(result)
        memory.record_state(
            candidate_id, "rejected" if result.decision == "reject" else "evaluated"
        )
    except (OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Originality evaluation failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


@originality_app.command("brief")
def originality_brief(
    text: str,
    language: str = typer.Option("English"),
    category: str = typer.Option(""),
    tone: str = typer.Option(""),
    concept: str = typer.Option(""),
    concept_id: str = typer.Option(""),
    structure: str = typer.Option(""),
) -> None:
    """Evaluate an unsaved creative brief without generating content or calling a provider."""
    from uuid import uuid4

    root = find_project_root()
    record = {
        "candidate_id": f"brief-{uuid4().hex[:12]}",
        "display_text": text,
        "language": language,
        "script": "Latin",
        "primary_category": category or None,
        "emotional_tone": tone or None,
        "concept": concept or None,
        "concept_id": concept_id or None,
        "format": structure or None,
    }
    try:
        memory = CreativeMemory(root)
        fingerprint = fingerprint_from_record(record, provenance="brief")
        memory.save_fingerprint(fingerprint)
        result = OriginalityEngine().evaluate(
            fingerprint,
            memory.recent_all(limit=100),
            reference_text_hashes=load_reference_text_hashes(root),
        )
        memory.save_evaluation(result)
        memory.record_state(
            fingerprint.fingerprint_id, "rejected" if result.decision == "reject" else "evaluated"
        )
    except (OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Brief evaluation failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


@originality_app.command("fingerprint")
def originality_fingerprint(fingerprint_id: str) -> None:
    """Inspect one locally stored creative fingerprint."""
    fingerprint = CreativeMemory(find_project_root()).get(fingerprint_id)
    if fingerprint is None:
        typer.echo("Creative fingerprint was not found.", err=True)
        raise typer.Exit(code=2)
    typer.echo(fingerprint.to_json())


@originality_app.command("brief-file")
def originality_saved_brief(brief_or_candidate_id: str) -> None:
    """Evaluate a saved Phase 12 brief with its local background and typography fingerprints."""
    root = find_project_root()
    path = find_saved_brief(root, brief_or_candidate_id)
    if path is None:
        typer.echo("Saved creative brief was not found.", err=True)
        raise typer.Exit(code=2)
    try:
        memory = CreativeMemory(root)
        fingerprint = fingerprint_from_saved_brief(path)
        memory.save_fingerprint(fingerprint, state="evaluated")
        result = OriginalityEngine().evaluate(
            fingerprint,
            memory.recent_all(limit=100),
            reference_text_hashes=load_reference_text_hashes(root),
        )
        memory.save_evaluation(result)
    except (OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Saved brief evaluation failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


@originality_app.command("history")
def originality_history(
    window_days: int = typer.Option(30, min=1, max=36500),
    limit: int = typer.Option(30, min=1, max=1000),
) -> None:
    """List selected, exported and owner-confirmed published history separately."""
    items = CreativeMemory(find_project_root()).history(limit=limit, days=window_days)
    typer.echo(
        json.dumps(
            [
                {
                    "id": item.fingerprint_id,
                    "category": item.content.category,
                    "language": item.content.language,
                    "scene": item.background.scene_category,
                    "artist": item.music.artist,
                    "provenance": item.provenance,
                }
                for item in items
            ],
            ensure_ascii=False,
            indent=2,
        )
    )


@originality_app.command("warnings")
def originality_warnings(limit: int = typer.Option(100, min=1, max=1000)) -> None:
    """Review recent local reject, warning and manual-review decisions."""
    items = CreativeMemory(find_project_root()).recent_evaluations(limit=limit)
    visible = [
        item for item in items if item["decision"] in {"reject", "warning", "review_required"}
    ]
    typer.echo(json.dumps(visible, ensure_ascii=False, indent=2))


@originality_app.command("state")
def originality_state(fingerprint_id: str, state: str, note: str = typer.Option("")) -> None:
    """Record a candidate lifecycle event; export is not treated as publication."""
    try:
        CreativeMemory(find_project_root()).record_state(fingerprint_id, state, note)
    except (OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Lifecycle update failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Recorded lifecycle state: {state}.")


@originality_app.command("override")
def originality_override(fingerprint_id: str, decision: str, rationale: str) -> None:
    """Log a justified owner review override without clearing licensing or privacy gates."""
    try:
        CreativeMemory(find_project_root()).override(fingerprint_id, decision, rationale)
    except (OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Owner override was not recorded: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(
        "Override recorded as an audit event; it does not grant production or rights clearance."
    )


@originality_app.command("gallery")
def originality_gallery(open_report: bool = typer.Option(True, "--open/--no-open")) -> None:
    """Generate and optionally open the private Phase 16 synthetic review gallery."""
    try:
        report = write_phase16_gallery(find_project_root())
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        typer.echo(f"Originality gallery could not be generated: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(str(report))
    if open_report:
        webbrowser.open(report.as_uri())


@research_watchlist_app.command("import-reference-mappings")
def research_watchlist_import_reference_mappings(
    path: Path,
) -> None:
    """Import owner-reviewed usernames mapped from saved original Reel links."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise ValueError("Mapping JSON must use schema_version 1.")
        imported = CreatorWatchlist(find_project_root()).import_reference_mappings(
            payload.get("mappings")
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        typer.echo(f"Reference creator mappings could not be imported: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(
        json.dumps(
            {
                "reference_mappings_imported": imported,
                "watchlist_path": str(CreatorWatchlist(find_project_root()).path),
                "status": (
                    "publisher attribution recorded; original authorship and account "
                    "suitability remain separate"
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


@research_app.command("meta-run")
def research_meta_run(
    max_creators: int = typer.Option(
        6, min=1, max=10, help="Enabled candidates to check sequentially."
    ),
    per_creator: int = typer.Option(5, min=1, max=25, help="Recent media records per account."),
    open_report: bool = typer.Option(
        True, "--open/--no-open", help="Open the private report in the browser."
    ),
    refresh_verified: bool = typer.Option(
        False, "--refresh-verified", help="Refresh accounts verified within the last 30 days."
    ),
    username: str | None = typer.Option(
        None, "--username", help="Verify only this exact watchlist username."
    ),
) -> None:
    """Run a bounded read-only Meta Business Discovery pilot."""
    root = find_project_root()
    try:
        engine = ResearchEngine(root)
        result = engine.run_meta(
            max_creators=max_creators,
            per_creator=per_creator,
            refresh_verified=refresh_verified,
            username=username,
        )
        report = write_research_report(root, result.run_id)
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        typer.echo(f"Meta research run failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    typer.echo(f"Private review: {report}")
    if open_report:
        webbrowser.open(report.as_uri())
    if result.status == "failed":
        raise typer.Exit(code=1)


@research_app.command("run")
def research_run(
    category: list[str] = _RESEARCH_CATEGORY_OPTION,
    language: list[str] = _RESEARCH_LANGUAGE_OPTION,
    region: str = typer.Option("IN", "--region"),
    window: str = typer.Option("7d", "--window"),
    youtube_api: bool = typer.Option(
        False,
        "--youtube-api",
        help="Blocked: policy guidance prohibits this workflow's derived classifications.",
    ),
) -> None:
    """Run bounded sequential public research and write a private review page."""
    root = find_project_root()
    try:
        engine = ResearchEngine(root)
        result = engine.run(
            categories=tuple(category),
            languages=tuple(language),
            region=region,
            window=window,
            include_youtube_api=youtube_api,
        )
        report = write_research_report(root, result.run_id)
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        typer.echo(f"Research run failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    typer.echo(f"Private review: {report}")
    if result.status == "failed":
        raise typer.Exit(code=1)


@research_app.command("runs")
def research_runs(limit: int = typer.Option(20, min=1, max=100)) -> None:
    """List saved local research runs."""
    typer.echo(
        json.dumps(
            ResearchEngine(find_project_root()).list_runs(limit), ensure_ascii=False, indent=2
        )
    )


@research_app.command("report")
def research_report(run_id: str, output: Path | None = _RESEARCH_OUTPUT_OPTION) -> None:
    """Regenerate the private HTML report for a saved run."""
    try:
        destination = write_research_report(find_project_root(), run_id, output)
    except (OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Could not write research report: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(str(destination))


@research_app.command("delete-local-data")
def research_delete_local_data(
    yes: bool = typer.Option(
        False, "--yes", help="Confirm deletion without an interactive prompt."
    ),
) -> None:
    """Delete the local research database and the standard private review report."""
    root = find_project_root()
    if not yes and not typer.confirm("Delete all research data and the default Phase 13 report?"):
        raise typer.Abort()
    engine = ResearchEngine(root)
    engine.store.delete_all()
    (root / "data" / "creator_watchlist.json").unlink(missing_ok=True)
    default_report = (
        root / "references" / "reports" / "internet-research" / "phase13-review" / "index.html"
    )
    default_report.unlink(missing_ok=True)
    typer.echo("Local research database and default Phase 13 report deleted.")
    typer.echo("Custom report exports must be deleted from their chosen output paths separately.")


@quality_app.command("status")
def quality_status() -> None:
    """Show local quality assessment storage and version."""
    from reelstudio.quality.engine import ASSESSMENT_VERSION

    store = QualityStore(find_project_root())
    typer.echo(
        json.dumps(
            {
                "assessment_version": ASSESSMENT_VERSION,
                "saved_assessments": store.count(),
                "database": str(store.path),
                "inference": "none; deterministic local checks",
            },
            indent=2,
        )
    )


@quality_app.command("brief")
def quality_brief(
    text: str,
    candidate_id: str = typer.Option("manual-brief"),
    language: str = typer.Option("English"),
    category: str = typer.Option(""),
    tone: str = typer.Option(""),
    duration: float | None = typer.Option(None, min=1, max=60),
    background_eligible: bool | None = typer.Option(
        None, "--background-eligible/--background-ineligible"
    ),
    provenance: str = typer.Option(""),
    contrast: float | None = typer.Option(None, min=1, max=21),
    safe_area_ok: bool | None = typer.Option(None, "--safe-area-ok/--unsafe-area"),
) -> None:
    """Assess supplied content and available creative metadata before rendering."""
    root = find_project_root()
    assessment = QualityEngine().assess_pre_render(
        AssessmentInput(
            candidate_id,
            text,
            language,
            category,
            tone,
            duration_seconds=duration,
            background_eligible=background_eligible,
            background_provenance=provenance or None,
            contrast_ratio=contrast,
            safe_area_ok=safe_area_ok,
        )
    )
    QualityStore(root).save(assessment)
    typer.echo(json.dumps(assessment.to_dict(), ensure_ascii=False, indent=2))


@quality_app.command("candidate")
def quality_candidate(candidate_id: str) -> None:
    """Assess a saved Phase 10 candidate using its local metadata."""
    root = find_project_root()
    record = ContentStore(root).get_candidate(candidate_id)
    if record is None:
        typer.echo("Saved candidate was not found.", err=True)
        raise typer.Exit(code=2)
    text = str(record.get("display_text") or record.get("text") or "")
    if not text:
        typer.echo("Saved candidate contains no readable text field.", err=True)
        raise typer.Exit(code=2)
    fingerprint = fingerprint_from_record(record)
    memory = CreativeMemory(root)
    # Generated/evaluated/rejected candidates are not publication history; prevent self-reviews.
    history = [
        item
        for item in memory.history(limit=100, states=("selected", "exported", "published"))
        if item.fingerprint_id not in {candidate_id, fingerprint.fingerprint_id}
    ]
    originality_result = (
        OriginalityEngine().evaluate(
            fingerprint,
            history,
            reference_text_hashes=load_reference_text_hashes(root),
        )
        if history
        else None
    )
    assessment = QualityEngine().assess_pre_render(
        AssessmentInput(
            candidate_id,
            text,
            record.get("language"),
            record.get("primary_category"),
            record.get("emotional_tone"),
            reading_seconds=record.get("reading_time_seconds"),
            originality=(
                {
                    "decision": originality_result.decision,
                    "comparison_count": len(originality_result.matches),
                    "signal_count": sum(len(match.signals) for match in originality_result.matches),
                }
                if originality_result
                else {
                    "decision": "not_assessed",
                    "comparison_count": 0,
                    "reason": "no selected/exported/published history",
                }
            ),
        )
    )
    QualityStore(root).save(assessment)
    typer.echo(json.dumps(assessment.to_dict(), ensure_ascii=False, indent=2))


@quality_app.command("brief-file")
def quality_brief_file(path: Path) -> None:
    """Assess a saved Phase 12 brief using linked composition measurements when present."""
    try:
        brief = json.loads(path.read_text(encoding="utf-8"))
        content = brief["content"]
        composition_path = path.with_name(
            f"{path.stem.replace('brief-', 'reel-')}.composition.json"
        )
        composition = (
            json.loads(composition_path.read_text(encoding="utf-8"))
            if composition_path.is_file()
            else {}
        )
        linked_evidence: dict[str, object] = {}
        render = composition.get("render", {})
        video_path = Path(str(render.get("video", ""))) if render.get("video") else None
        manifest_value = render.get("metadata")
        manifest_path = Path(str(manifest_value)) if manifest_value else None
        if video_path and manifest_path and video_path.is_file() and manifest_path.is_file():
            linked = build_evidence(path, composition_path, manifest_path, video_path)
            linked_evidence = linked.to_dict()
        selected = composition.get("selected", {})
        bounds = selected.get("normalized_bounds")
        safe_area = composition.get("typography_spec", {}).get("safe_area", {})
        safe = (
            (
                bool(bounds)
                and bounds[0] >= safe_area.get("left", 0.08)
                and bounds[1] >= safe_area.get("top", 0.08)
                and bounds[2] <= 1 - safe_area.get("right", 0.08)
                and bounds[3] <= 1 - safe_area.get("bottom", 0.14)
            )
            if bounds
            else None
        )
        assessment = QualityEngine().assess_pre_render(
            AssessmentInput(
                candidate_id=str(content["candidate_id"]),
                text=str(content["display_text"]),
                language=content.get("language"),
                category=content.get("category"),
                tone=content.get("emotional_tone"),
                reading_seconds=float(content.get("reading_time_seconds", 0)) or None,
                duration_seconds=float(brief.get("playback", {}).get("duration_seconds", 0))
                or None,
                background_eligible=brief.get("background", {}).get("production_eligible"),
                background_provenance=str(brief.get("background", {}).get("source_page", ""))
                or None,
                typography={"actual_font_size": selected.get("actual_font_size")}
                if selected.get("actual_font_size")
                else {},
                contrast_ratio=selected.get("readability", {}).get(
                    "contrast_ratio_10th_percentile"
                ),
                safe_area_ok=safe,
                evidence=linked_evidence,
            )
        )
        QualityStore(find_project_root()).save(assessment)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError, sqlite3.Error) as exc:
        typer.echo(f"Creative brief assessment failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(assessment.to_dict(), ensure_ascii=False, indent=2))


@quality_app.command("video")
def quality_video(
    path: Path,
    candidate_id: str = typer.Option("rendered-asset"),
    width: int = typer.Option(1080, min=64, max=4320),
    height: int = typer.Option(1920, min=64, max=7680),
    duration: float | None = typer.Option(None, min=1, max=60),
    evidence_file: Path | None = _QUALITY_EVIDENCE_OPTION,
) -> None:
    """Probe, fully decode and sample the actual encoded video."""
    try:
        linked_evidence: dict[str, object] = {}
        background_mode = None
        if evidence_file is not None:
            evidence = verify_evidence_manifest(evidence_file)
            if Path(evidence.source_paths["encoded"]).resolve() != path.resolve():
                raise EvidenceAssociationError(
                    "Evidence file is bound to a different encoded output."
                )
            linked_evidence = evidence.to_dict()
            background_mode = str(evidence.background.get("mode", "")) or None
            if duration is None:
                expected = evidence.render_configuration.get("duration_seconds")
                duration = float(expected) if expected is not None else None
        assessment = QualityEngine().assess_post_render(
            path,
            resolve_media_tools(),
            candidate_id=candidate_id,
            expected_size=(width, height),
            expected_duration=duration,
            evidence=linked_evidence,
            background_mode=background_mode,
        )
        QualityStore(find_project_root()).save(assessment)
    except (OSError, MediaToolError, sqlite3.Error, ValueError) as exc:
        typer.echo(f"Post-render assessment failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(assessment.to_dict(), ensure_ascii=False, indent=2))


@quality_app.command("latest")
def quality_latest(candidate_id: str | None = None) -> None:
    """Show the latest saved assessment, optionally for one candidate."""
    result = QualityStore(find_project_root()).latest(candidate_id)
    if result is None:
        typer.echo("No saved quality assessment was found.", err=True)
        raise typer.Exit(code=2)
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@quality_app.command("feedback")
def quality_feedback(assessment_id: str, decision: str, reason: str) -> None:
    """Append owner quality feedback without changing assessment evidence."""
    try:
        QualityStore(find_project_root()).record_feedback(assessment_id, decision, reason)
    except (ValueError, sqlite3.Error) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    typer.echo("Owner feedback recorded in the local assessment ledger.")


@quality_app.command("gallery")
def quality_gallery(open_report: bool = typer.Option(True, "--open/--no-open")) -> None:
    """Create and optionally open the private Phase 17 evaluation fixture gallery."""
    report = write_quality_gallery(find_project_root())
    typer.echo(str(report))
    if open_report:
        webbrowser.open(report.as_uri())


@ranking_app.command("pool")
def ranking_pool(
    pool_file: Path,
    mode: str = typer.Option("evaluation", "--mode"),
    target_count: int = typer.Option(2, "--target", min=1, max=20),
) -> None:
    """Rank a JSON object containing a `candidates` array of CandidateRecord objects."""
    try:
        raw = json.loads(pool_file.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or not isinstance(raw.get("candidates"), list):
            raise ValueError("Pool JSON must contain a candidates array.")
        if mode not in {"evaluation", "production"}:
            raise ValueError("Mode must be evaluation or production.")
        candidates = [CandidateRecord.from_dict(item) for item in raw["candidates"]]
        root = find_project_root()
        policy_path = root / "config" / "ranking.yaml"
        session = RankingEngine(RankingPolicy.from_yaml(policy_path)).rank(
            candidates, mode=mode, target_count=target_count
        )
        RankingStore(root).save_session(session)
    except (OSError, ValueError, TypeError, json.JSONDecodeError, sqlite3.Error) as exc:
        typer.echo(f"Candidate ranking failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(session.to_dict(), ensure_ascii=True))


@ranking_app.command("evaluation")
def ranking_evaluation(target_count: int = typer.Option(2, "--target", min=1, max=5)) -> None:
    """Rank up to nine existing Phase 17 renders plus nine saved Phase 10 candidates locally."""
    try:
        root = find_project_root()
        rendered_dir = (
            root / "references" / "reports" / "quality-assessment" / "phase17-review" / "reels"
        )
        candidates = [
            load_brief_candidate(root, path)
            for path in sorted(rendered_dir.glob("reel-*.brief.json"))
        ]
        seen = {candidate.candidate_id for candidate in candidates}
        for raw in ContentStore(root).candidates():
            if len(candidates) >= 18:
                break
            if (
                raw.get("candidate_id") in seen
                or raw.get("record_status") != "usable"
                or str(raw.get("script", "")).casefold() != "latin"
                or str(raw.get("language", "")).casefold() not in {"english", "hindi", "hinglish"}
            ):
                continue
            candidates.append(load_candidate_record(root, str(raw["candidate_id"])))
            seen.add(str(raw["candidate_id"]))
        policy = RankingPolicy.from_yaml(root / "config" / "ranking.yaml")
        session = RankingEngine(policy).rank(
            candidates, mode="evaluation", target_count=target_count
        )
        RankingStore(root).save_session(session)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        typer.echo(f"Local evaluation failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(session.to_dict(), ensure_ascii=True))


@ranking_app.command("candidate")
def ranking_candidate(
    candidate_id: str,
    mode: str = typer.Option("evaluation", "--mode"),
    target_count: int = typer.Option(1, "--target", min=1, max=20),
) -> None:
    """Load and rank one saved local candidate without external inference."""
    try:
        root = find_project_root()
        candidate = load_candidate_record(root, candidate_id)
        policy = RankingPolicy.from_yaml(root / "config" / "ranking.yaml")
        session = RankingEngine(policy).rank([candidate], mode=mode, target_count=target_count)
        RankingStore(root).save_session(session)
    except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
        typer.echo(f"Candidate ranking failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(session.to_dict(), ensure_ascii=True))


@ranking_app.command("inspect")
def ranking_inspect(session_id: str | None = None) -> None:
    """Inspect a persisted session by ID, or the most recent session."""
    store = RankingStore(find_project_root())
    result = store.get_session(session_id) if session_id else store.latest_session()
    if result is None:
        typer.echo("No ranking session was found.", err=True)
        raise typer.Exit(code=2)
    typer.echo(json.dumps(result, ensure_ascii=True, indent=2))


@ranking_app.command("plan")
def ranking_plan(
    session_id: str, candidate_id: str, attempt: int = typer.Option(1, min=1, max=3)
) -> None:
    """Plan targeted corrections from the candidate's actual saved assessment."""
    store = RankingStore(find_project_root())
    session = store.get_session(session_id)
    if session is None:
        typer.echo("Ranking session was not found.", err=True)
        raise typer.Exit(code=2)
    row = next(
        (item for item in session["candidate_records"] if item["candidate_id"] == candidate_id),
        None,
    )
    if row is None:
        typer.echo("Candidate was not present in this session.", err=True)
        raise typer.Exit(code=2)
    candidate = CandidateRecord.from_dict(row)
    previous_actions = store.correction_history(session_id, candidate_id)
    unresolved_or_verified = tuple(
        str(item.get("issue_id")) for item in previous_actions if item.get("status") != "failed"
    )
    actions = plan_corrections(
        candidate,
        session_id=session_id,
        attempt=attempt,
        failed_actions=unresolved_or_verified,
    )
    for action in actions:
        store.record_action(action.to_dict())
    typer.echo(json.dumps([item.to_dict() for item in actions], ensure_ascii=True, indent=2))


@ranking_app.command("revise")
def ranking_revise(session_id: str, action_id: str, revision_input: Path) -> None:
    """Create an immutable child revision using actual correction input JSON."""
    store = RankingStore(find_project_root())
    action_raw = store.get_action(action_id)
    if action_raw is None or action_raw.get("session_id") != session_id:
        typer.echo("Correction action was not found in this session.", err=True)
        raise typer.Exit(code=2)
    try:
        raw = json.loads(revision_input.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Revision input must be a JSON object.")
        if set(raw) - {"revised_text", "music_recommendation", "background"}:
            raise ValueError("Revision input has unsupported fields.")
        parent = store.get_revision(str(action_raw["source_revision_id"]))
        if parent is None:
            raise ValueError("Source revision was not found.")
        candidate = CandidateRecord.from_dict(parent)
        from reelstudio.ranking.models import CorrectiveAction

        action = CorrectiveAction(**action_raw)
        if action.music_recommendation_required and not isinstance(
            raw.get("music_recommendation"), dict
        ):
            raise ValueError(
                "Music correction requires an actual named recommendation or direction."
            )
        if action.needs_new_background and not isinstance(raw.get("background"), dict):
            raise ValueError(
                "Background correction requires a locally available background record."
            )
        revised = apply_revision(
            candidate,
            action,
            revised_text=raw.get("revised_text"),
            music_recommendation=raw.get("music_recommendation"),
            background=raw.get("background"),
        )
        store.save_revision(session_id, revised)
        store.record_action(
            {**action.to_dict(), "status": "applied", "result_revision_id": revised.revision_id}
        )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, sqlite3.Error) as exc:
        typer.echo(f"Revision failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(revised.to_dict(), ensure_ascii=True, indent=2))


@ranking_app.command("history")
def ranking_history(candidate_id: str, session_id: str | None = None) -> None:
    """Show immutable revision lineage and optional session correction history."""
    store = RankingStore(find_project_root())
    payload = {"revisions": store.revision_history(candidate_id)}
    if session_id:
        payload["corrections"] = store.correction_history(session_id, candidate_id)
    typer.echo(json.dumps(payload, ensure_ascii=True, indent=2))


@ranking_app.command("reassess")
def ranking_reassess(session_id: str, candidate_file: Path) -> None:
    """Attach fresh quality/originality evidence to one exact revision and rerank its pool."""
    try:
        root = find_project_root()
        store = RankingStore(root)
        previous = store.get_session(session_id)
        if previous is None:
            raise ValueError("Ranking session was not found.")
        raw = json.loads(candidate_file.read_text(encoding="utf-8"))
        revised = CandidateRecord.from_dict(raw)
        assessment = revised.quality_assessment
        if assessment.get("candidate_id") not in {None, revised.candidate_id}:
            raise ValueError("Reassessment is linked to a different candidate.")
        if assessment.get("revision_id") != revised.revision_id:
            raise ValueError("Fresh assessment must be bound to the exact revised revision_id.")
        revised = CandidateRecord.from_dict({**revised.to_dict(), "lifecycle": "evaluated"})
        records = [
            CandidateRecord.from_dict(item)
            for item in previous["candidate_records"]
            if item["candidate_id"] != revised.candidate_id
        ]
        records.append(revised)
        mode = previous.get("mode", "evaluation")
        session = RankingEngine(RankingPolicy.from_yaml(root / "config" / "ranking.yaml")).rank(
            records,
            mode=mode,
            target_count=int(previous.get("target_count", 2)),
            session_id=session_id,
            provider_usage=previous.get("provider_usage", {}),
        )
        for action in store.correction_history(session_id, revised.candidate_id):
            if action.get("result_revision_id") != revised.revision_id:
                continue
            observed = next(
                (
                    item
                    for item in assessment.get("checks", [])
                    if item.get("check_id") == action.get("issue_id")
                ),
                None,
            )
            status = (
                "verified"
                if observed and observed.get("status") == "pass"
                else "failed"
                if observed and observed.get("status") in {"fail", "warning"}
                else "blocked"
            )
            store.record_action(
                {
                    **action,
                    "status": status,
                    "verification": {
                        "assessment_revision_id": revised.revision_id,
                        "check_id": action.get("issue_id"),
                        "observed_status": observed.get("status") if observed else None,
                        "reason": None if observed else "The corrected issue was not reassessed.",
                    },
                }
            )
        store.save_revision(session_id, revised)
        store.save_session(session)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, sqlite3.Error) as exc:
        typer.echo(f"Reassessment failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(session.to_dict(), ensure_ascii=True))


@ranking_app.command("gallery")
def ranking_gallery(open_report: bool = typer.Option(True, "--open/--no-open")) -> None:
    """Generate a private local ranking-session review page."""
    from reelstudio.ranking.gallery import write_ranking_gallery

    report = write_ranking_gallery(find_project_root())
    typer.echo(str(report))
    if open_report:
        webbrowser.open(report.as_uri())


@pipeline_app.command("plan")
def pipeline_plan(
    mode: str = typer.Option("evaluation", "--mode"),
    live: bool = typer.Option(False, "--live", help="Plan up to three free-tier inference calls."),
) -> None:
    """Show candidate targets, stage dependencies, and production blockers without execution."""
    from reelstudio.pipeline.engine import PipelineEngine

    try:
        plan = PipelineEngine(find_project_root()).plan(mode=mode, live=live)
    except (OSError, ValueError) as exc:
        typer.echo(f"Pipeline planning failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(plan.to_dict(), ensure_ascii=True, indent=2))


@pipeline_app.command("run")
def pipeline_run(
    mode: str = typer.Option("evaluation", "--mode", help="evaluation or production."),
    live: bool = typer.Option(False, "--live", help="Use the verified Gemini free-tier provider."),
    saved_only: bool = typer.Option(
        False,
        "--saved-only",
        help="Run offline with already saved usable candidates; no mock output is substituted.",
    ),
    open_report: bool = typer.Option(True, "--open/--no-open"),
) -> None:
    """Run the complete bounded candidate-to-package workflow."""
    from reelstudio.pipeline.engine import PipelineEngine, PipelineError

    try:
        result = PipelineEngine(find_project_root()).run(
            mode=mode, live=live, saved_only=saved_only
        )
    except (OSError, ValueError, PipelineError) as exc:
        typer.echo(f"Pipeline stopped: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result.to_dict(), ensure_ascii=True, indent=2))
    if open_report:
        webbrowser.open(result.gallery_path.as_uri())


@pipeline_app.command("resume")
def pipeline_resume(
    session_id: str,
    live: bool = typer.Option(False, "--live", help="Resume incomplete live generation if needed."),
    saved_only: bool = typer.Option(False, "--saved-only"),
    open_report: bool = typer.Option(True, "--open/--no-open"),
) -> None:
    """Resume a persisted pipeline session, reusing complete generations and renders."""
    from reelstudio.pipeline.engine import PipelineEngine, PipelineError

    store = PipelineEngine(find_project_root())
    session = store.store.session(session_id)
    if session is None:
        typer.echo("Pipeline session was not found.", err=True)
        raise typer.Exit(code=2)
    try:
        result = store.run(
            mode=str(session["mode"]),
            live=live,
            saved_only=saved_only,
            resume_session_id=session_id,
        )
    except (OSError, ValueError, PipelineError) as exc:
        typer.echo(f"Pipeline resume stopped: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result.to_dict(), ensure_ascii=True, indent=2))
    if open_report:
        webbrowser.open(result.gallery_path.as_uri())


@pipeline_app.command("gallery")
def pipeline_gallery(
    session_id: str | None = None,
    open_report: bool = typer.Option(True, "--open/--no-open"),
) -> None:
    """Generate or open the private pipeline review page for a saved session."""
    from reelstudio.pipeline.gallery import write_pipeline_gallery
    from reelstudio.pipeline.store import PipelineStore

    root = find_project_root()
    session = (
        PipelineStore(root).session(session_id) if session_id else PipelineStore(root).latest()
    )
    if session is None:
        typer.echo("No pipeline session was found.", err=True)
        raise typer.Exit(code=2)
    report = write_pipeline_gallery(root, str(session["session_id"]))
    typer.echo(str(report))
    if open_report:
        webbrowser.open(report.as_uri())


@pipeline_app.command("status")
def pipeline_status(session_id: str) -> None:
    """Return structured session progress and per-candidate lifecycle for local clients."""
    from reelstudio.pipeline.engine import PipelineEngine

    status = PipelineEngine(find_project_root()).session_status(session_id)
    if status is None:
        typer.echo("Pipeline session was not found.", err=True)
        raise typer.Exit(code=2)
    typer.echo(json.dumps(status, ensure_ascii=True, indent=2))


@pipeline_app.command("selected")
def pipeline_selected(session_id: str) -> None:
    """List selected local package manifests without changing lifecycle history."""
    from reelstudio.pipeline.engine import PipelineEngine

    manifests = PipelineEngine(find_project_root()).selected_packages(session_id)
    typer.echo(json.dumps(manifests, ensure_ascii=True, indent=2))


@pipeline_app.command("validate-modes")
def pipeline_validate_modes(candidate_id: str) -> None:
    """Render a saved candidate with explicit static, animated-photo and moving modes."""
    from reelstudio.pipeline.engine import PipelineEngine, PipelineError

    try:
        result = PipelineEngine(find_project_root()).validate_background_modes(candidate_id)
    except (OSError, ValueError, PipelineError) as exc:
        typer.echo(f"Mode validation failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=True, indent=2))


@pipeline_app.command("validate-corrections")
def pipeline_validate_corrections(candidate_id: str) -> None:
    """Run the local music-repair and production-background-blocker fixtures."""
    from reelstudio.pipeline.engine import PipelineEngine, PipelineError

    try:
        result = PipelineEngine(find_project_root()).validate_nonrender_corrections(candidate_id)
    except (OSError, ValueError, PipelineError) as exc:
        typer.echo(f"Correction validation failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=True, indent=2))


@app.command("ui")
def local_web_ui(
    port: int = typer.Option(8765, min=1024, max=65535, help="Local loopback port."),
    open_browser: bool = typer.Option(True, "--open/--no-open"),
) -> None:
    """Build and open the local single-page ReelStudio application."""
    from reelstudio.webapp import serve

    root = find_project_root()
    try:
        serve(root, port=port, open_browser=open_browser)
    except (OSError, ValueError) as exc:
        typer.echo(f"Local UI could not start: {exc}", err=True)
        raise typer.Exit(code=1) from exc


@schedule_app.command("status")
def schedule_status() -> None:
    """Show real Task Scheduler registration and persisted execution status."""
    from reelstudio.scheduling.service import ScheduleService

    try:
        value = ScheduleService(find_project_root()).status()
    except (OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(f"Schedule status failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(value, ensure_ascii=True, indent=2))


@schedule_app.command("enable")
def schedule_enable(
    at: str = typer.Option(..., "--at", help="Daily 24-hour local time, HH:MM."),
    timezone: str = typer.Option("Asia/Kolkata", "--timezone"),
    quantity: int = typer.Option(2, min=1, max=2),
    mode: str = typer.Option("evaluation", help="evaluation or production."),
    missed_policy: str = typer.Option("recover_latest", help="recover_latest or skip."),
    offline_test: bool = typer.Option(
        False, "--offline-test", help="Explicitly use saved evaluation candidates."
    ),
    confirm: bool = typer.Option(
        False, "--confirm", help="Required to register recurring generation."
    ),
) -> None:
    """Register the named user-scoped Windows daily task after explicit confirmation."""
    from dataclasses import replace

    from reelstudio.scheduling.service import ScheduleService

    service = ScheduleService(find_project_root())
    config = replace(
        service.store.config(),
        enabled=True,
        daily_time=at,
        timezone=timezone,
        quantity=quantity,
        mode=mode,
        missed_policy=missed_policy,
        saved_candidate_test=offline_test,
    )
    try:
        result = service.configure(config.to_dict(), activation_confirmed=confirm)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        typer.echo(f"Schedule was not enabled: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=True, indent=2))


@schedule_app.command("disable")
def schedule_disable() -> None:
    """Disable only ReelStudio's own daily task without deleting its execution history."""
    from dataclasses import replace

    from reelstudio.scheduling.service import ScheduleService

    service = ScheduleService(find_project_root())
    try:
        result = service.configure(
            replace(service.store.config(), enabled=False).to_dict(), activation_confirmed=False
        )
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        typer.echo(f"Schedule could not be disabled: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=True, indent=2))


@schedule_app.command("remove-task")
def schedule_remove_task(
    confirm: bool = typer.Option(
        False, "--confirm", help="Required; removes only ReelStudio-DailyGeneration."
    ),
) -> None:
    """Remove only ReelStudio's named daily task; keep local execution history."""
    from reelstudio.scheduling.service import ScheduleService

    if not confirm:
        typer.echo("Pass --confirm to remove the exact ReelStudio daily task.", err=True)
        raise typer.Exit(code=2)
    service = ScheduleService(find_project_root())
    try:
        service.tasks.remove()
        from dataclasses import replace

        service.store.save_config(replace(service.store.config(), enabled=False))
        result = service.status()
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        typer.echo(f"ReelStudio task was not removed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=True, indent=2))


@schedule_app.command("run")
def schedule_run(
    trigger: str = typer.Option("scheduled", help="scheduled, manual or test."),
    test_mode: bool = typer.Option(False, "--test-mode"),
    occurrence_key: str = typer.Option("", help="Unique key required for the one-time test task."),
) -> None:
    """Run one headless scheduled, manual or explicitly saved-only test operation."""
    from reelstudio.scheduling.service import ScheduleService

    service = ScheduleService(find_project_root())
    try:
        if trigger == "scheduled":
            result = service.scheduled_run()
        elif trigger == "manual":
            result = service.run_now(occurrence_key or str(uuid.uuid4()))
        elif trigger == "test":
            result = service.test_run(occurrence_key, test_mode=test_mode)
        else:
            raise ValueError("Trigger must be scheduled, manual or test.")
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        typer.echo(f"Scheduled pipeline operation stopped: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=True, indent=2))
    if result.get("state") in {"failed", "blocked"}:
        raise typer.Exit(code=1)


@schedule_app.command("recover")
def schedule_recover(execution_id: str = typer.Argument(None)) -> None:
    """Retry or resume the latest eligible failed scheduled session."""
    from reelstudio.scheduling.service import ScheduleService

    try:
        result = ScheduleService(find_project_root()).recover(execution_id)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        typer.echo(f"Scheduled recovery stopped: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, ensure_ascii=True, indent=2))


@schedule_app.command("test-task")
def schedule_test_task(
    delay_minutes: int = typer.Option(
        2, min=1, max=10, help="One-time delay for the offline task test."
    ),
    status_only: bool = typer.Option(
        False,
        "--status-only",
        help="Schedule a zero-generation Task Scheduler trigger smoke test.",
    ),
) -> None:
    """Register an offline saved-candidate test or zero-generation trigger smoke test."""
    from reelstudio.scheduling.windows import TEST_TASK_PREFIX, WindowsTaskScheduler

    root = find_project_root()
    task_name = TEST_TASK_PREFIX + uuid.uuid4().hex[:12]
    occurrence = "test_" + uuid.uuid4().hex
    arguments = (
        "schedule status"
        if status_only
        else f"schedule run --trigger test --test-mode --occurrence-key {occurrence}"
    )
    try:
        WindowsTaskScheduler().register_test(root, task_name, arguments, delay_minutes)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.echo(f"One-time offline test task was not registered: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(
        json.dumps(
            {
                "registered": True,
                "task_name": task_name,
                "scheduled_in_minutes": delay_minutes,
                "mode": "scheduler_status_smoke" if status_only else "evaluation",
                "saved_candidates_only": not status_only,
                "provider_requests": 0,
                "cleanup_command": f'reel schedule remove-test-task "{task_name}" --confirm',
            },
            indent=2,
        )
    )


@schedule_app.command("remove-test-task")
def schedule_remove_test_task(
    task_name: str,
    confirm: bool = typer.Option(False, "--confirm"),
) -> None:
    """Remove only an exact ReelStudio Phase 21 one-time test task."""
    from reelstudio.scheduling.windows import WindowsTaskScheduler

    if not confirm:
        typer.echo("Pass --confirm to remove this named ReelStudio test task.", err=True)
        raise typer.Exit(code=2)
    try:
        WindowsTaskScheduler().remove_test(task_name)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.echo(f"Test task was not removed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps({"removed": True, "task_name": task_name}, indent=2))


@reliability_app.command("health")
def reliability_health() -> None:
    """Run local-only prerequisite checks; no provider requests are made."""
    typer.echo(json.dumps(health_snapshot(find_project_root()), indent=2))


@reliability_app.command("storage")
def reliability_storage() -> None:
    """Report local disk and ReelStudio storage usage without deleting files."""
    typer.echo(json.dumps(storage_snapshot(find_project_root()), indent=2))


@reliability_app.command("recovery")
def reliability_recovery() -> None:
    """Preview pending session dispositions without resuming or changing them."""
    try:
        result = recovery_snapshot(find_project_root())
    except (OSError, sqlite3.Error, ValueError) as exc:
        typer.echo(f"Recovery inventory failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))


@reliability_app.command("cleanup")
def reliability_cleanup(
    apply: bool = typer.Option(False, "--apply", help="Delete eligible stale temporary files."),
    confirm: bool = typer.Option(False, "--confirm", help="Confirm the displayed cleanup scope."),
    minimum_age_hours: int = typer.Option(24, min=1, max=8760),
) -> None:
    """Preview stale temp files; deletion is limited to fixed output/cache temp patterns."""
    try:
        result = cleanup_temporary_files(
            find_project_root(), apply=apply, confirm=confirm, minimum_age_hours=minimum_age_hours
        )
    except (OSError, RuntimeError, ValueError) as exc:
        typer.echo(f"Temporary cleanup stopped safely: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))


@reliability_app.command("backup")
def reliability_backup(
    destination: Path = _RELIABILITY_BACKUP_DESTINATION_OPTION,
) -> None:
    """Back up the state database and non-secret runtime configuration locally."""
    try:
        result = backup_state(find_project_root(), destination)
    except (BackupError, OSError, sqlite3.Error) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))


@reliability_app.command("restore-test")
def reliability_restore_test(
    backup: Path = _RELIABILITY_RESTORE_BACKUP_OPTION,
    destination: Path = _RELIABILITY_RESTORE_DESTINATION_OPTION,
) -> None:
    """Verify a backup by restoring to a new isolated directory, never the active project."""
    try:
        result = verify_backup(backup, destination)
    except (BackupError, OSError, ValueError, sqlite3.Error) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))
