import json

import pytest
from typer.testing import CliRunner

from reelstudio.cli import app
from reelstudio.knowledge.base import (
    KnowledgeError,
    build_knowledge,
    inspect_profile,
    list_profiles,
    query_knowledge,
    query_reference_term_support,
    validate_knowledge,
    write_knowledge_report,
)
from reelstudio.references.database import connect_database

runner = CliRunner()


def _seed_semantics(root, *, count: int = 4) -> None:
    connection = connect_database(root)
    try:
        for index in range(count):
            reference_id = f"ref_{index:064x}"
            sha = f"{index:064x}"
            connection.execute(
                "INSERT INTO reference_assets(reference_id,sha256,media_type,file_size,"
                "source_mtime_ns,created_at,updated_at) "
                "VALUES(?,?,'image',1,1,'now','now')",
                (reference_id, sha),
            )
            connection.execute(
                "INSERT INTO reference_locations(reference_id,relative_path,present,file_size,"
                "source_mtime_ns,first_seen_at,last_seen_at) "
                "VALUES(?,?,1,1,1,'now','now')",
                (reference_id, f"synthetic/{index}.png"),
            )
            connection.execute(
                """INSERT INTO reference_analyses
                   (reference_id,schema_version,analyzer_version,technical_status,visual_status,
                    motion_status,semantic_status,technical_json,visual_json,motion_json,
                    typography_json,content_json,provenance_json,warnings_json,updated_at)
                   VALUES(?,'1.0','fixture','complete','complete','not_applicable','complete',
                          '{}','{}','{}','{}','{}','{}','[]','now')""",
                (reference_id,),
            )
            observations = [
                {
                    "dimension": "content",
                    "attribute": "primary_category",
                    "value": "Poetry",
                    "confidence": "high",
                    "evidence": [
                        {
                            "source": "image",
                            "timestamp_ms": None,
                            "details": "synthetic fixture evidence",
                        }
                    ],
                },
                {
                    "dimension": "emotion",
                    "attribute": "mood",
                    "value": "melancholy",
                    "confidence": "medium",
                    "evidence": [
                        {
                            "source": "image",
                            "timestamp_ms": None,
                            "details": "synthetic fixture evidence",
                        }
                    ],
                },
                {
                    "dimension": "typography",
                    "attribute": "alignment",
                    "value": "center",
                    "confidence": "high",
                    "evidence": [
                        {
                            "source": "image",
                            "timestamp_ms": None,
                            "details": "synthetic fixture evidence",
                        }
                    ],
                },
                {
                    "dimension": "content",
                    "attribute": "visible_text",
                    "value": "PRIVATE QUOTE MUST NOT LEAK",
                    "confidence": "high",
                    "evidence": [
                        {
                            "source": "image",
                            "timestamp_ms": None,
                            "details": "PRIVATE EVIDENCE MUST NOT LEAK",
                        }
                    ],
                },
            ]
            payload = {
                "observations": observations,
                "relationships": [
                    {
                        "source_dimension": "emotion",
                        "source_attribute": "mood",
                        "target_dimension": "content",
                        "target_attribute": "primary_category",
                        "description": "private relationship detail",
                        "confidence": "medium",
                        "evidence": [
                            {
                                "source": "image",
                                "timestamp_ms": None,
                                "details": "PRIVATE RELATION MUST NOT LEAK",
                            }
                        ],
                    }
                ],
            }
            connection.execute(
                """INSERT INTO semantic_analyses(reference_id,source_sha256,schema_version,
                   prompt_version,provider,model,status,result_json,updated_at)
                   VALUES(?,?,'1.0','test','synthetic','fixture',
                   'complete',?,'now')""",
                (reference_id, sha, json.dumps(payload)),
            )
            if index == 0:
                connection.execute(
                    "INSERT INTO reference_annotations(reference_id,annotations_json,updated_at) "
                    "VALUES(?,?,?)",
                    (
                        reference_id,
                        json.dumps({"values": {"category": "Heartbreak"}, "provenance": {}}),
                        "now",
                    ),
                )
        connection.commit()
    finally:
        connection.close()


def test_build_is_idempotent_and_normalizes_clear_variants(tmp_path) -> None:
    _seed_semantics(tmp_path)

    first = build_knowledge(tmp_path)
    second = build_knowledge(tmp_path)

    assert first["changed"] is True
    assert first["source_reference_count"] == 4
    assert first["observation_count"] == 16
    assert first["relationship_count"] == 4
    assert first["profile_count"] > 0
    assert second["changed"] is False
    connection = connect_database(tmp_path)
    try:
        term = connection.execute(
            "SELECT canonical_value,variants_json,support_count FROM knowledge_terms "
            "WHERE dimension='typography' AND attribute='alignment'"
        ).fetchone()
        assert term["canonical_value"] == "centered"
        assert json.loads(term["variants_json"]) == ["center"]
        assert term["support_count"] == 4
        corrected = connection.execute(
            "SELECT support_count FROM knowledge_terms WHERE dimension='content' "
            "AND attribute='primary_category' AND canonical_value='poetry'"
        ).fetchone()
        assert corrected[0] == 3
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM knowledge_terms WHERE attribute='visible_text'"
            ).fetchone()[0]
            == 0
        )
        human = connection.execute(
            "SELECT human_confirmed_count FROM knowledge_terms WHERE dimension='content' "
            "AND attribute='primary_category' AND canonical_value='heartbreak'"
        ).fetchone()
        assert human[0] == 1
    finally:
        connection.close()


def test_profiles_retrieval_unknowns_and_private_report(tmp_path) -> None:
    _seed_semantics(tmp_path)
    build_knowledge(tmp_path)

    result = query_knowledge(tmp_path, {"emotion": "melancholic", "category": "poetry"})
    wrong_dimension = query_knowledge(tmp_path, {"emotion": "poetry"})
    missing = query_knowledge(tmp_path, {"aesthetic": "nonexistent"})
    profiles = list_profiles(tmp_path)
    profile = inspect_profile(tmp_path, profiles[0]["profile_id"])
    report = write_knowledge_report(tmp_path).read_text(encoding="utf-8")

    assert result["status"] == "matches"
    assert set(result["results"][0]["matched_filters"]) == {"emotion", "category"}
    assert wrong_dimension["status"] == "insufficient_evidence"
    assert missing["status"] == "insufficient_evidence"
    assert profile["support_count"] >= 3
    assert "not a causal" in profile["limitations"][0]
    assert "PRIVATE QUOTE MUST NOT LEAK" not in report
    assert "PRIVATE EVIDENCE MUST NOT LEAK" not in report
    assert "PRIVATE RELATION MUST NOT LEAK" not in report


def test_reference_term_support_normalizes_language_but_does_not_infer_shayari(
    tmp_path,
) -> None:
    _seed_semantics(tmp_path)
    connection = connect_database(tmp_path)
    try:
        for row in connection.execute(
            "SELECT reference_id,result_json FROM semantic_analyses"
        ).fetchall():
            payload = json.loads(row["result_json"])
            payload["observations"].append(
                {
                    "dimension": "content",
                    "attribute": "language",
                    "value": "en",
                    "confidence": "high",
                    "evidence": [],
                }
            )
            connection.execute(
                "UPDATE semantic_analyses SET result_json=? WHERE reference_id=?",
                (json.dumps(payload), row["reference_id"]),
            )
        connection.commit()
    finally:
        connection.close()
    build_knowledge(tmp_path)

    supported = query_reference_term_support(
        tmp_path, {"category": "poetry", "language": "English"}
    )
    unsupported = query_reference_term_support(
        tmp_path, {"category": "shayari", "language": "Hindi"}
    )

    assert supported["joint_reference_support"] == 3
    assert supported["filters"]["language"]["unique_reference_support"] == 4
    assert unsupported["filters"]["category"]["unique_reference_support"] == 0
    assert unsupported["joint_reference_support"] == 0
    assert "not current popularity" in supported["interpretation"]


def test_atomic_failure_preserves_previous_snapshot(tmp_path) -> None:
    _seed_semantics(tmp_path)
    initial = build_knowledge(tmp_path)
    connection = connect_database(tmp_path)
    try:
        connection.execute("""CREATE TRIGGER fail_profile_insert BEFORE INSERT ON knowledge_profiles
                             BEGIN SELECT RAISE(ABORT,'synthetic failure'); END""")
        connection.commit()
        connection.execute(
            "UPDATE semantic_analyses SET updated_at='changed' WHERE reference_id=?",
            ("ref_0000000000000000000000000000000000000000000000000000000000000000",),
        )
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(KnowledgeError):
        build_knowledge(tmp_path, force=True)

    connection = connect_database(tmp_path)
    try:
        metadata = connection.execute(
            "SELECT input_fingerprint FROM knowledge_meta WHERE singleton=1"
        ).fetchone()[0]
        assert metadata == initial["input_fingerprint"]
        assert (
            connection.execute("SELECT COUNT(*) FROM knowledge_profiles").fetchone()[0]
            == initial["profile_count"]
        )
    finally:
        connection.close()


def test_validate_detects_removed_or_stale_source(tmp_path) -> None:
    _seed_semantics(tmp_path)
    build_knowledge(tmp_path)
    assert validate_knowledge(tmp_path)["valid"]
    connection = connect_database(tmp_path)
    try:
        connection.execute(
            "UPDATE reference_locations SET present=0 WHERE relative_path='synthetic/0.png'"
        )
        connection.commit()
    finally:
        connection.close()
    result = validate_knowledge(tmp_path)
    assert not result["valid"]
    assert not result["fingerprint_current"]


def test_semantic_source_hash_mismatch_is_excluded(tmp_path) -> None:
    _seed_semantics(tmp_path)
    connection = connect_database(tmp_path)
    try:
        connection.execute(
            "UPDATE semantic_analyses SET source_sha256='stale' WHERE reference_id=?",
            ("ref_0000000000000000000000000000000000000000000000000000000000000000",),
        )
        connection.commit()
    finally:
        connection.close()
    result = build_knowledge(tmp_path)
    assert result["source_reference_count"] == 3


def test_schema_migrates_v5_database_without_losing_phase2_rows(tmp_path) -> None:
    connection = connect_database(tmp_path)
    connection.execute("PRAGMA user_version=5")
    connection.close()

    connection = connect_database(tmp_path)
    try:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 6
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {
            "semantic_analyses",
            "knowledge_meta",
            "knowledge_terms",
            "knowledge_profiles",
        } <= tables
    finally:
        connection.close()


def test_knowledge_cli_build_query_validate_and_report(tmp_path, monkeypatch) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    _seed_semantics(tmp_path)
    monkeypatch.chdir(tmp_path)

    built = runner.invoke(app, ["knowledge", "build"])
    queried = runner.invoke(app, ["knowledge", "query", "--emotion", "melancholic"])
    validated = runner.invoke(app, ["knowledge", "validate"])
    reported = runner.invoke(app, ["knowledge", "report"])

    assert built.exit_code == 0, built.output
    assert '"source_reference_count": 4' in built.output
    assert queried.exit_code == 0, queried.output
    assert '"status": "matches"' in queried.output
    assert validated.exit_code == 0, validated.output
    assert '"valid": true' in validated.output
    assert reported.exit_code == 0, reported.output
    assert (tmp_path / "references" / "reports" / "creative-knowledge.html").is_file()
    assert (tmp_path / "references" / "reports" / "phase3-validation-report.json").is_file()
