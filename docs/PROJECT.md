# ReelStudio Project

Phases 0–6 are completed and approved. Stage 1 Foundation is 100% complete; Stage 2 Premium Video Rendering is 60%
complete; 7 of 25 phases are complete (28%). Phase 5, Static Background Renderer, was approved on 2026-12-17 and is
checkpointed on `main`. Phase 6, Moving Background Renderer, was approved on 2026-12-18 after review of its 15-Reel
gallery. Phase 7, Intelligent Visual Composition, is authorized and active. Phase 5 implementation and operating limits are documented in
[`STATIC_BACKGROUND_RENDERER.md`](STATIC_BACKGROUND_RENDERER.md). The Creative Knowledge Base's implementation and
privacy boundaries are documented in [`CREATIVE_KNOWLEDGE_BASE.md`](CREATIVE_KNOWLEDGE_BASE.md).
Phase 6 specifications and current limitations are documented in
[`MOVING_BACKGROUND_RENDERER.md`](MOVING_BACKGROUND_RENDERER.md). Phase 7 design is documented in
[`INTELLIGENT_VISUAL_COMPOSITION.md`](INTELLIGENT_VISUAL_COMPOSITION.md).

## Vision

ReelStudio is a fully automated, local-first system that generates two premium-quality Instagram Reels every day.
It learns from an initial collection of authorized reference Reels, retains that knowledge locally, and explores permitted
internet sources for recent trends. It creates original, emotionally engaging content in English, Hindi and Hinglish.

## Expected behavior

- Discover and retain authorized reference patterns.
- Generate multiple reel candidates across flexible creative categories.
- Select static photographs, animated photographs or moving footage when appropriate.
- Apply premium typography, composition, effects and real-world aesthetics.
- Evaluate originality and quality.
- Produce covers, captions, hashtags and music recommendations.
- Use local scheduling in a later phase.

The user manually transfers the two selected Reels to a phone, chooses suitable trending music in Instagram, and publishes
them. ReelStudio will not publish to Instagram or attach music automatically.

## Non-negotiable requirements

- Zero-cost software and service budget.
- Limited-resource operation on Windows ARM64 or x64 hardware.
- No paid APIs or subscriptions.
- No unauthorized scraping or copyrighted media reuse.
- No hardcoded secrets.
- Minimal dependencies.
- Premium visual quality and flexible creative output.
- Local-first storage and processing.

## Scope and exclusions

The project advances only within the explicitly authorized roadmap phase. Phase 4 implements approved typography overlays.
Phase 5 implements local rendering from manually supplied photographs with optional photo-only motion; moving-footage
rendering, automatic media discovery, background-aware creative selection, AI content generation, trend research, music
recommendation, scheduling and ranking remain in their later phases.

## Final success criteria

The complete system repeatedly produces two original, technically valid, visually premium Reels per day without paid services,
with clear user controls and robust local recovery.
