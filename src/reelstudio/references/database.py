import sqlite3
from pathlib import Path

DATABASE_SCHEMA_VERSION = 6


class ReferenceDatabaseError(RuntimeError):
    """Raised when the local reference database cannot be initialized."""


def connect_database(project_root: Path) -> sqlite3.Connection:
    database_path = project_root / "data" / "references.sqlite3"
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")

    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version > DATABASE_SCHEMA_VERSION:
        connection.close()
        raise ReferenceDatabaseError(
            f"Reference database schema {version} is newer than supported "
            f"schema {DATABASE_SCHEMA_VERSION}"
        )
    if version == 0:
        try:
            connection.executescript(
                """
                CREATE TABLE reference_assets (
                    reference_id TEXT PRIMARY KEY,
                    sha256 TEXT NOT NULL UNIQUE,
                    media_type TEXT NOT NULL CHECK (media_type IN ('image', 'video')),
                    file_size INTEGER NOT NULL CHECK (file_size >= 0),
                    source_mtime_ns INTEGER NOT NULL,
                    inventory_status TEXT NOT NULL DEFAULT 'ready'
                        CHECK (inventory_status IN ('ready', 'failed')),
                    last_error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE reference_locations (
                    location_id INTEGER PRIMARY KEY,
                    reference_id TEXT NOT NULL REFERENCES reference_assets(reference_id),
                    relative_path TEXT NOT NULL,
                    present INTEGER NOT NULL DEFAULT 1 CHECK (present IN (0, 1)),
                    file_size INTEGER NOT NULL CHECK (file_size >= 0),
                    source_mtime_ns INTEGER NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    UNIQUE (reference_id, relative_path)
                );
                CREATE INDEX reference_locations_path_idx
                    ON reference_locations(relative_path, present);

                CREATE TABLE reference_analyses (
                    reference_id TEXT PRIMARY KEY REFERENCES reference_assets(reference_id),
                    schema_version TEXT NOT NULL,
                    analyzer_version TEXT NOT NULL,
                    technical_status TEXT NOT NULL,
                    visual_status TEXT NOT NULL DEFAULT 'pending',
                    motion_status TEXT NOT NULL DEFAULT 'pending',
                    semantic_status TEXT NOT NULL DEFAULT 'pending',
                    technical_json TEXT NOT NULL,
                    visual_json TEXT NOT NULL DEFAULT '{}',
                    motion_json TEXT NOT NULL DEFAULT '{}',
                    typography_json TEXT NOT NULL DEFAULT '{}',
                    content_json TEXT NOT NULL DEFAULT '{}',
                    provenance_json TEXT NOT NULL DEFAULT '{}',
                    warnings_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE reference_annotations (
                    reference_id TEXT PRIMARY KEY REFERENCES reference_assets(reference_id),
                    annotations_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE reference_frames (
                    reference_id TEXT NOT NULL REFERENCES reference_assets(reference_id),
                    source_sha256 TEXT NOT NULL,
                    timestamp_ms INTEGER NOT NULL CHECK (timestamp_ms >= 0),
                    relative_path TEXT NOT NULL,
                    frame_sha256 TEXT,
                    width INTEGER,
                    height INTEGER,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (reference_id, source_sha256, timestamp_ms)
                );

                CREATE TABLE semantic_analyses (
                    reference_id TEXT PRIMARY KEY REFERENCES reference_assets(reference_id),
                    source_sha256 TEXT NOT NULL,
                    schema_version TEXT NOT NULL,
                    prompt_version TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('complete', 'partial', 'failed')),
                    result_json TEXT NOT NULL,
                    corrections_json TEXT NOT NULL DEFAULT '{}',
                    usage_json TEXT NOT NULL DEFAULT '{}',
                    error_code TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE semantic_provider_usage (
                    provider TEXT NOT NULL,
                    usage_date TEXT NOT NULL,
                    request_count INTEGER NOT NULL DEFAULT 0 CHECK (request_count >= 0),
                    PRIMARY KEY (provider, usage_date)
                );

                """
            )
            _create_semantic_tables(connection)
            connection.execute("PRAGMA user_version = 5")
        except sqlite3.DatabaseError as exc:
            connection.close()
            raise ReferenceDatabaseError(f"Could not initialize reference database: {exc}") from exc
    elif version == 1:
        try:
            with connection:
                connection.execute("ALTER TABLE reference_frames ADD COLUMN frame_sha256 TEXT")
                connection.execute(
                    "ALTER TABLE reference_analyses ADD COLUMN visual_status "
                    "TEXT NOT NULL DEFAULT 'pending'"
                )
                connection.execute(
                    "ALTER TABLE reference_analyses ADD COLUMN motion_status "
                    "TEXT NOT NULL DEFAULT 'pending'"
                )
                connection.execute(
                    "ALTER TABLE reference_analyses ADD COLUMN provenance_json "
                    "TEXT NOT NULL DEFAULT '{}'"
                )
                _create_annotation_table(connection)
                connection.execute("PRAGMA user_version = 4")
        except sqlite3.DatabaseError as exc:
            connection.close()
            raise ReferenceDatabaseError(
                f"Could not upgrade reference database schema: {exc}"
            ) from exc
    elif version == 2:
        try:
            with connection:
                connection.execute(
                    "ALTER TABLE reference_analyses ADD COLUMN visual_status "
                    "TEXT NOT NULL DEFAULT 'pending'"
                )
                connection.execute(
                    "ALTER TABLE reference_analyses ADD COLUMN motion_status "
                    "TEXT NOT NULL DEFAULT 'pending'"
                )
                connection.execute(
                    "ALTER TABLE reference_analyses ADD COLUMN provenance_json "
                    "TEXT NOT NULL DEFAULT '{}'"
                )
                _create_annotation_table(connection)
                connection.execute("PRAGMA user_version = 4")
        except sqlite3.DatabaseError as exc:
            connection.close()
            raise ReferenceDatabaseError(
                f"Could not upgrade reference database schema: {exc}"
            ) from exc
    elif version == 3:
        try:
            with connection:
                _create_annotation_table(connection)
                connection.execute("PRAGMA user_version = 4")
        except sqlite3.DatabaseError as exc:
            connection.close()
            raise ReferenceDatabaseError(
                f"Could not upgrade reference database schema: {exc}"
            ) from exc

    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version == 4:
        try:
            with connection:
                _create_semantic_tables(connection)
                connection.execute("PRAGMA user_version = 5")
        except sqlite3.DatabaseError as exc:
            connection.close()
            raise ReferenceDatabaseError(
                f"Could not upgrade semantic analysis storage: {exc}"
            ) from exc

    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version == 5:
        try:
            with connection:
                _create_knowledge_tables(connection)
                connection.execute("PRAGMA user_version = 6")
        except sqlite3.DatabaseError as exc:
            connection.close()
            raise ReferenceDatabaseError(
                f"Could not upgrade creative knowledge storage: {exc}"
            ) from exc

    return connection


def _create_annotation_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS reference_annotations (
            reference_id TEXT PRIMARY KEY REFERENCES reference_assets(reference_id),
            annotations_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


def _create_semantic_tables(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS semantic_analyses (
            reference_id TEXT PRIMARY KEY REFERENCES reference_assets(reference_id),
            source_sha256 TEXT NOT NULL,
            schema_version TEXT NOT NULL,
            prompt_version TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('complete', 'partial', 'failed')),
            result_json TEXT NOT NULL,
            corrections_json TEXT NOT NULL DEFAULT '{}',
            usage_json TEXT NOT NULL DEFAULT '{}',
            error_code TEXT,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS semantic_provider_usage (
            provider TEXT NOT NULL,
            usage_date TEXT NOT NULL,
            request_count INTEGER NOT NULL DEFAULT 0 CHECK (request_count >= 0),
            PRIMARY KEY (provider, usage_date)
        );
        """
    )


def _create_knowledge_tables(connection: sqlite3.Connection) -> None:
    """Create the private, rebuildable Phase 3 aggregate snapshot tables."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS knowledge_meta (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            input_fingerprint TEXT NOT NULL,
            built_at TEXT NOT NULL,
            source_reference_count INTEGER NOT NULL CHECK (source_reference_count >= 0),
            observation_count INTEGER NOT NULL CHECK (observation_count >= 0),
            relationship_count INTEGER NOT NULL CHECK (relationship_count >= 0),
            profile_count INTEGER NOT NULL CHECK (profile_count >= 0),
            term_count INTEGER NOT NULL CHECK (term_count >= 0)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS knowledge_terms (
            dimension TEXT NOT NULL,
            attribute TEXT NOT NULL,
            canonical_value TEXT NOT NULL,
            variants_json TEXT NOT NULL,
            support_reference_ids_json TEXT NOT NULL,
            support_count INTEGER NOT NULL CHECK (support_count >= 1),
            confidence_counts_json TEXT NOT NULL,
            human_confirmed_count INTEGER NOT NULL DEFAULT 0 CHECK (human_confirmed_count >= 0),
            PRIMARY KEY (dimension, attribute, canonical_value)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS knowledge_profiles (
            profile_id TEXT PRIMARY KEY,
            profile_type TEXT NOT NULL,
            signature_json TEXT NOT NULL,
            shared_features_json TEXT NOT NULL,
            support_reference_ids_json TEXT NOT NULL,
            support_count INTEGER NOT NULL CHECK (support_count >= 3),
            confidence_level TEXT NOT NULL,
            limitations_json TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS knowledge_relationship_patterns (
            pattern_id TEXT PRIMARY KEY,
            source_dimension TEXT NOT NULL,
            source_attribute TEXT NOT NULL,
            source_value TEXT NOT NULL,
            target_dimension TEXT NOT NULL,
            target_attribute TEXT NOT NULL,
            target_value TEXT NOT NULL,
            support_reference_ids_json TEXT NOT NULL,
            support_count INTEGER NOT NULL CHECK (support_count >= 1),
            record_count INTEGER NOT NULL CHECK (record_count >= support_count),
            confidence_counts_json TEXT NOT NULL,
            evidence_level TEXT NOT NULL
        )
        """
    )
