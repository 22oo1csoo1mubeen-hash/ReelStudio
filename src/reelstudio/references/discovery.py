import hashlib
from pathlib import Path

from reelstudio.references.models import (
    IMAGE_SUFFIXES,
    VIDEO_SUFFIXES,
    DiscoveredMedia,
    DiscoveryResult,
)


def discover_media(project_root: Path) -> DiscoveryResult:
    """Find supported media recursively without following symlinks."""
    roots = (
        project_root / "references" / "images",
        project_root / "references" / "videos",
    )
    media: list[DiscoveredMedia] = []
    unsupported: list[str] = []

    for root in roots:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().casefold()):
            if path.is_symlink() or not path.is_file() or path.name == ".gitkeep":
                continue
            suffix = path.suffix.casefold()
            if suffix in IMAGE_SUFFIXES:
                media_type = "image"
            elif suffix in VIDEO_SUFFIXES:
                media_type = "video"
            else:
                unsupported.append(path.relative_to(project_root).as_posix())
                continue
            media.append(
                DiscoveredMedia(
                    path=path,
                    relative_path=path.relative_to(project_root).as_posix(),
                    media_type=media_type,
                )
            )

    media.sort(key=lambda item: item.relative_path.casefold())
    return DiscoveryResult(media=tuple(media), unsupported=tuple(sorted(unsupported)))


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Hash a stable file snapshot; report if it changes while being read."""
    before = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(chunk_size):
            digest.update(chunk)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise OSError("File changed while its content hash was being calculated")
    return digest.hexdigest()
