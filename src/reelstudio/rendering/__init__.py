"""Local Reel rendering modules and unified rendering interface."""

__all__ = ["ReelRenderer", "STANDARD_REEL_PROFILE"]


def __getattr__(name: str):
    if name in __all__:
        from reelstudio.rendering.unified import STANDARD_REEL_PROFILE, ReelRenderer

        return {"ReelRenderer": ReelRenderer, "STANDARD_REEL_PROFILE": STANDARD_REEL_PROFILE}[name]
    raise AttributeError(name)
