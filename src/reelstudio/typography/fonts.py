"""Local font catalog, license metadata and SFNT character-coverage inspection."""

from __future__ import annotations

import base64
import hashlib
import json
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class FontLibraryError(RuntimeError):
    """Raised when local font assets or their provenance are unavailable."""


@dataclass(frozen=True)
class FontFile:
    path: Path
    style: str
    weight: tuple[int, int]
    sha256: str
    url: str


@dataclass(frozen=True)
class FontFamily:
    family: str
    category: str
    license_file: str
    source_revision: str
    files: tuple[FontFile, ...]


class FontCatalog:
    def __init__(self, project_root: Path) -> None:
        self.root = project_root
        self.library = project_root / "assets" / "fonts" / "library"
        manifest_path = self.library / "manifest.json"
        try:
            raw: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.license = raw["license"]
            self.families = {
                entry["family"]: FontFamily(
                    family=entry["family"],
                    category=entry["category"],
                    license_file=entry["license_file"],
                    source_revision=entry["source_revision"],
                    files=tuple(
                        FontFile(
                            path=self.library / item["path"],
                            style=item["style"],
                            weight=tuple(item["weight"]),
                            sha256=item["sha256"],
                            url=item["url"],
                        )
                        for item in entry["files"]
                    ),
                )
                for entry in raw["families"]
            }
        except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
            raise FontLibraryError(f"Could not load the local font manifest: {exc}") from exc
        self._font_cache: dict[Path, tuple[tuple[int, int], bytes]] = {}
        self._cmap_cache: dict[Path, tuple[tuple[int, int], set[int]]] = {}

    def list(self) -> list[dict[str, Any]]:
        output = []
        for family in self.families.values():
            files = []
            for font in family.files:
                if not font.path.is_file():
                    raise FontLibraryError(f"Missing local font file: {font.path.name}")
                digest = hashlib.sha256(font.path.read_bytes()).hexdigest().upper()
                if digest != font.sha256.upper():
                    raise FontLibraryError(f"Font checksum mismatch: {font.path.name}")
                files.append(
                    {
                        "file": font.path.name,
                        "style": font.style,
                        "weight": font.weight,
                        "sha256": digest,
                    }
                )
            license_path = self.library / family.license_file
            if (
                not license_path.is_file()
                or "SIL OPEN FONT LICENSE" not in license_path.read_text(encoding="utf-8").upper()
            ):
                raise FontLibraryError(f"Missing OFL text for {family.family}")
            output.append(
                {
                    "family": family.family,
                    "category": family.category,
                    "license": self.license,
                    "source_revision": family.source_revision,
                    "files": files,
                }
            )
        return output

    def css(self, family_names: set[str]) -> str:
        rules: list[str] = []
        for name in family_names:
            family = self.families.get(name)
            if family is None:
                continue
            for font in family.files:
                encoded = base64.b64encode(self._font_data(font.path)).decode("ascii")
                rules.append(
                    "@font-face{font-family:'"
                    + name
                    + "';font-style:"
                    + font.style
                    + ";font-weight:"
                    + str(font.weight[0])
                    + " "
                    + str(font.weight[1])
                    + ";src:url(data:font/ttf;base64,"
                    + encoded
                    + ") format('truetype');font-display:block;}"
                )
        return "\n".join(rules)

    def _font_data(self, path: Path) -> bytes:
        stat = path.stat()
        fingerprint = (stat.st_size, stat.st_mtime_ns)
        cached = self._font_cache.get(path)
        if cached is None or cached[0] != fingerprint:
            cached = (fingerprint, path.read_bytes())
            self._font_cache[path] = cached
            self._cmap_cache.pop(path, None)
        return cached[1]

    def _font_cmap(self, path: Path) -> set[int]:
        stat = path.stat()
        fingerprint = (stat.st_size, stat.st_mtime_ns)
        cached = self._cmap_cache.get(path)
        if cached is None or cached[0] != fingerprint:
            cached = (fingerprint, _cmap_codepoints(self._font_data(path)))
            self._cmap_cache[path] = cached
        return cached[1]

    def coverage(self, family_name: str, text: str) -> dict[str, Any]:
        family = self.families.get(family_name)
        if family is None:
            return {
                "supported": False,
                "missing": sorted({f"U+{ord(c):04X}" for c in text if not c.isspace()}),
                "reason": "font_not_bundled",
            }
        covered: set[int] = set()
        font_files = list(family.files)
        from reelstudio.typography.spec import script_for

        script = script_for(text)
        if script in {"devanagari", "mixed"}:
            fallback_name = (
                "Noto Sans Devanagari"
                if "Sans" in family_name or family_name == "Inter"
                else "Noto Serif Devanagari"
            )
            fallback = self.families.get(fallback_name)
            if fallback is not None and fallback_name != family_name:
                font_files.extend(fallback.files)
        for font in font_files:
            covered.update(self._font_cmap(font.path))
        ignorables = {0x200C, 0x200D, 0xFE0E, 0xFE0F, *range(0xFE00, 0xFE10)}
        missing = sorted(
            {
                ord(char)
                for char in text
                if not char.isspace() and ord(char) not in covered and ord(char) not in ignorables
            }
        )
        return {
            "supported": not missing,
            "missing": [f"U+{cp:04X}" for cp in missing],
            "reason": None if not missing else "missing_glyph_coverage",
        }

    def css_family_stack(self, primary: str, script: str) -> str:
        if script in {"devanagari", "mixed"}:
            fallback = self.devanagari_fallback(primary)
            return f"'{primary}','{fallback}',Nirmala UI,Mangal,sans-serif"
        if script == "latin":
            return f"'{primary}',Arial,sans-serif"
        return f"'{primary}','Noto Sans Devanagari',Nirmala UI,sans-serif"

    @staticmethod
    def devanagari_fallback(primary: str) -> str:
        return (
            "Noto Sans Devanagari"
            if "Sans" in primary or primary == "Inter"
            else "Noto Serif Devanagari"
        )


def _cmap_codepoints(data: bytes) -> set[int]:
    if len(data) < 12:
        raise FontLibraryError("Invalid or truncated TTF.")
    table_count = struct.unpack_from(">H", data, 4)[0]
    cmap_offset = None
    for index in range(table_count):
        record = 12 + index * 16
        if data[record : record + 4] == b"cmap":
            cmap_offset = struct.unpack_from(">I", data, record + 8)[0]
            break
    if cmap_offset is None:
        raise FontLibraryError("Font does not include a cmap table.")
    num_tables = struct.unpack_from(">H", data, cmap_offset + 2)[0]
    subtables = []
    for index in range(num_tables):
        record = cmap_offset + 4 + index * 8
        platform, encoding, offset = struct.unpack_from(">HHI", data, record)
        sub = cmap_offset + offset
        fmt = struct.unpack_from(">H", data, sub)[0]
        rank = 2 if fmt == 12 else 1 if fmt == 4 else 0
        if rank and (platform == 0 or (platform == 3 and encoding in (1, 10))):
            subtables.append((rank, fmt, sub))
    if not subtables:
        raise FontLibraryError("No Unicode cmap format 4 or 12 in font.")
    points: set[int] = set()
    for _, fmt, offset in sorted(subtables, reverse=True):
        if fmt == 12:
            length = struct.unpack_from(">I", data, offset + 4)[0]
            groups = struct.unpack_from(">I", data, offset + 12)[0]
            if offset + length > len(data):
                raise FontLibraryError("Truncated cmap format 12.")
            for index in range(groups):
                start, end, glyph = struct.unpack_from(">III", data, offset + 16 + index * 12)
                if glyph:
                    points.update(range(start, end + 1))
        else:
            length = struct.unpack_from(">H", data, offset + 2)[0]
            end_count_offset = offset + 14
            segment_count = struct.unpack_from(">H", data, offset + 6)[0] // 2
            end_codes = struct.unpack_from(f">{segment_count}H", data, end_count_offset)
            start_offset = end_count_offset + segment_count * 2 + 2
            starts = struct.unpack_from(f">{segment_count}H", data, start_offset)
            delta_offset = start_offset + segment_count * 2
            deltas = struct.unpack_from(f">{segment_count}h", data, delta_offset)
            range_offset = delta_offset + segment_count * 2
            ranges = struct.unpack_from(f">{segment_count}H", data, range_offset)
            for i, (start, end) in enumerate(zip(starts, end_codes, strict=True)):
                for cp in range(start, end + 1):
                    if ranges[i] == 0:
                        glyph = (cp + deltas[i]) & 0xFFFF
                    else:
                        glyph_at = range_offset + i * 2 + ranges[i] + (cp - start) * 2
                        if glyph_at + 2 > offset + length:
                            continue
                        glyph = struct.unpack_from(">H", data, glyph_at)[0]
                        if glyph:
                            glyph = (glyph + deltas[i]) & 0xFFFF
                    if glyph:
                        points.add(cp)
    return points
