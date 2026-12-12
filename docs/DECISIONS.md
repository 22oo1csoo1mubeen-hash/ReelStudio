# Architectural Decisions

## ADR-001: Standard src-layout package

- Status: Accepted
- Decision: Use `src/reelstudio` with an installable `reelstudio` package.
- Rationale: Clear import boundaries and editable installation.
- Alternatives: Flat layout.
- Unresolved: None.

## ADR-002: Typer and YAML

- Status: Accepted
- Decision: Use Typer for CLI and PyYAML for configuration.
- Rationale: Lightweight, maintainable and appropriate for the Phase 1 scope.
- Alternatives: Click, argparse and JSON.
- Unresolved: Future provider configuration may require additional validation.

## ADR-003: SQLite for persistent data

- Status: Accepted for future implementation
- Decision: Use SQLite for persistent local state.
- Rationale: Built-in, local and low-overhead.
- Alternatives: File-only storage.
- Unresolved: Final schema is deferred.

## ADR-004: No premature future dependencies

- Status: Accepted
- Decision: Install only Typer and PyYAML for runtime plus Pytest and Ruff for development.
- Rationale: Minimize resource use and ARM64 compatibility risk.
- Alternatives: Installing the full future stack now.
- Unresolved: Browser, AI, image and embedding dependencies will be introduced only in their implementation phases.

## ADR-005: Windows ARM64 first environment check

- Status: Accepted
- Decision: Document Python 3.12 ARM64 findings and avoid assumptions about native support.
- Rationale: The host is ARM64 and dependency binaries may differ.
- Alternatives: None in this phase.
- Unresolved: Later x64 emulation may be preferable if ARM64 packages lack support.
