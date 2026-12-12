from pathlib import Path


def find_project_root(start: Path | None = None) -> Path:
    """Find the nearest ReelStudio root containing pyproject.toml."""
    current = (start or Path.cwd()).resolve()
    if (current / "pyproject.toml").is_file():
        return current
    for parent in current.parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    package_root = Path(__file__).resolve().parents[2]
    if (package_root / "pyproject.toml").is_file():
        return package_root
    raise FileNotFoundError("Could not find ReelStudio project root")


def ensure_project_directories(project_root: Path) -> list[Path]:
    """Create standard writable project directories without touching existing files."""
    directories = [
        project_root / "references" / "images",
        project_root / "references" / "videos",
        project_root / "references" / "analysis",
        project_root / "references" / "annotations",
        project_root / "references" / "reports",
        project_root / "assets" / "fonts",
        project_root / "assets" / "images",
        project_root / "assets" / "videos",
        project_root / "data" / "knowledge",
        project_root / "data" / "trends",
        project_root / "cache" / "references" / "frames",
        project_root / "cache" / "references" / "thumbnails",
        project_root / "cache" / "references" / "contact-sheets",
        project_root / "cache",
        project_root / "output",
        project_root / "logs",
    ]
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
    return directories
