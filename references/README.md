# Local Reference Library

This directory holds authorized reference media and generated local reports. Reference media is private and must
not be committed to Git.

## Collection

Place only owned, licensed or explicitly authorized images and videos in:

- `references/images/`
- `references/videos/`

Do not upload private media to external services without explicit user approval. Phase 2B Gemini transmission was
specifically authorized and completed. Do not place downloaded media, credentials or personal notes inside source files.

## Commands

```powershell
reel references scan
reel references list
reel references inspect <reference-id>
reel references analyze --id <reference-id>
reel references annotate <reference-id> --data '{"category":"poetry","tags":["example"]}'
reel references report --format html
reel references report --format json
reel references semantic --help
reel references semantic-status
reel references semantic-report
```

`analyze` records only local technical and Pillow/NumPy visual measurements. It does not identify emotion, narrative,
subjects or cinematic quality by itself. Video analysis uses sparse representative frames and reports low-confidence
temporal differences. Manual annotations are explicit human observations and preserve field-level provenance.

Phase 2B adds semantic analysis adapters. The approved corpus was analyzed with Gemini; Ollama remains an optional local
adapter. Cloud providers require `--allow-external-media` on each run and explicit user approval before reference images
or video frames are transmitted. For any future reanalysis, review `docs/SEMANTIC_ANALYSIS.md`, run a representative pilot
first, and validate it before processing the broader collection. Semantic reports embed private previews and must remain
local.

## Local storage

- SQLite inventory: `data/references.sqlite3`
- Representative video frames: `cache/references/frames/`
- Reports: `references/reports/`
- Frame and database files are ignored by Git.
- Reports may contain file paths and human annotations; review them before sharing.
