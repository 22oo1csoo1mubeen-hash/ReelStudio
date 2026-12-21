"""Dated model capability and free-tier eligibility registry."""

from reelstudio.intelligence.contracts import Capability, ModelSpec

MODEL_REGISTRY = {
    "gemini": ModelSpec(
        provider="gemini",
        model="gemini-3.5-flash-lite",
        capabilities=frozenset(
            {Capability.TEXT, Capability.STRUCTURED, Capability.REASONING, Capability.VISION}
        ),
        free_tier_eligible=True,
        verified_on="2026-12-21",
        modalities=("text", "image"),
        availability_note=(
            "Official Google pricing/model documentation lists free-tier inference; "
            "exact project quota "
            "is account-specific and not locally verified."
        ),
    ),
    "groq": ModelSpec(
        provider="groq",
        model="qwen/qwen3.8-27b",
        capabilities=frozenset(
            {Capability.TEXT, Capability.STRUCTURED, Capability.REASONING, Capability.VISION}
        ),
        free_tier_eligible=False,
        verified_on="2026-12-21",
        modalities=("text", "image"),
        enabled=False,
        availability_note=(
            "Previous account returned HTTP 403; current free-tier account eligibility "
            "not verified."
        ),
    ),
}

# The stronger Flash model is available for a bounded Phase 9 comparison only.
# The application's default remains gemini-3.5-flash-lite until quality is reviewed.
GEMINI_MODEL_REGISTRY = {
    spec.model: spec
    for spec in (
        MODEL_REGISTRY["gemini"],
        ModelSpec(
            provider="gemini",
            model="gemini-3.8-flash",
            capabilities=frozenset(
                {Capability.TEXT, Capability.STRUCTURED, Capability.REASONING, Capability.VISION}
            ),
            free_tier_eligible=True,
            verified_on="2026-12-21",
            modalities=("text", "image"),
            availability_note=(
                "Official Google model and pricing documentation lists free-tier inference; "
                "project-specific model availability and quota remain unverified."
            ),
        ),
    )
}

MOCK_MODEL = ModelSpec(
    provider="mock",
    model="deterministic-v1",
    capabilities=frozenset(Capability),
    free_tier_eligible=True,
    verified_on="local",
    modalities=("text", "image"),
)
