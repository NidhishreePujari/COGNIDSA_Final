"""P3/P4 — one canonical concept key, validated at every write boundary.

Contract:
- ``arrays/two-pointer`` is an ALIAS, never a second valid key;
- ``canonical_concept`` rejects unknown keys with the allowed list;
- existing split rows (slash + canonical) are merged by the DB migration;
- evidence rows are folded onto the canonical key on read and write;
- every write endpoint answers 400 for an unknown concept and never stores a
  row under it.
"""

import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clm_store import (
    VALID_CONCEPTS,
    canonical_concept,
    get_learner_concept,
    init_db,
    normalize_concept,
)
from evidence_logger import (
    get_recent_evidence,
    init_evidence_db,
    log_code_error,
    update_clm_from_evidence,
)
from server import app


def _insert_clm_row(
    db: str,
    learner_id: str,
    concept: str,
    mastery: float,
    misconceptions: str,
    severity: str,
    confidence: float,
    scores: str,
    updated: str,
) -> None:
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO clm_state (learner_id, concept, mastery, misconceptions, "
            "severity, confidence, misconception_scores, last_updated) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                learner_id,
                concept,
                mastery,
                misconceptions,
                severity,
                confidence,
                scores,
                updated,
            ),
        )
        conn.commit()


class TestCanonicalKey:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("arrays/two-pointer", "arrays_two_pointer"),
            ("arrays / two-pointer", "arrays_two_pointer"),
            ("ARRAYS/TWO-POINTER", "arrays_two_pointer"),
            ("  arrays/two-pointer  ", "arrays_two_pointer"),
            ("two-pointer", "arrays_two_pointer"),
            ("Array", "arrays_two_pointer"),
            ("Recursion", "recursion"),
            ("SORTING", "sorting"),
            ("arrays_two_pointer", "arrays_two_pointer"),
        ],
    )
    def test_aliases_fold_onto_the_canonical_key(self, raw, expected):
        assert normalize_concept(raw) == expected
        assert canonical_concept(raw) == expected

    def test_slash_form_is_not_a_valid_key(self):
        assert "arrays/two-pointer" not in VALID_CONCEPTS
        assert VALID_CONCEPTS == {"recursion", "sorting", "arrays_two_pointer"}

    @pytest.mark.parametrize("unknown", ["graphs", "dynamic programming", "", "  "])
    def test_unknown_concepts_are_rejected(self, unknown):
        with pytest.raises(ValueError) as exc:
            canonical_concept(unknown)
        assert "Allowed:" in str(exc.value)
        for key in VALID_CONCEPTS:
            assert key in str(exc.value)

    def test_unknown_passthrough_is_never_silently_invented(self):
        # normalize_concept keeps unknown text (so callers can report it), but
        # canonical_concept is the gate that refuses to store it.
        assert normalize_concept("quantum_magic") == "quantum_magic"
        with pytest.raises(ValueError):
            canonical_concept("quantum_magic")


class TestLegacyRowMigration:
    def test_slash_only_row_is_renamed(self, tmp_path):
        db = str(tmp_path / "migrate_single.db")
        init_db(db)
        _insert_clm_row(
            db, "learner-1", "arrays/two-pointer", 0.4, '["ARR-02"]',
            "moderate", 0.6, '{"ARR-02": 30}', "2026-01-01T00:00:00+00:00",
        )

        init_db(db)  # migration runs here

        record = get_learner_concept("learner-1", "arrays_two_pointer", db_path=db)
        assert record is not None
        assert record["concept"] == "arrays_two_pointer"
        assert record["misconceptions"] == ["ARR-02"]
        assert record["misconception_scores"] == {"ARR-02": 30}
        assert get_learner_concept("learner-1", "arrays/two-pointer", db_path=db) is not None

    def test_colliding_rows_are_merged_deterministically(self, tmp_path):
        db = str(tmp_path / "migrate_collision.db")
        init_db(db)
        _insert_clm_row(
            db, "learner-2", "arrays/two-pointer", 0.30, '["ARR-02"]',
            "high", 0.55, '{"ARR-02": 70}', "2026-01-01T00:00:00+00:00",
        )
        _insert_clm_row(
            db, "learner-2", "arrays_two_pointer", 0.60, '["ARR-03"]',
            "low", 0.80, '{"ARR-03": 20}', "2026-02-01T00:00:00+00:00",
        )

        init_db(db)

        with sqlite3.connect(db) as conn:
            rows = conn.execute(
                "SELECT concept, mastery, misconceptions, severity, "
                "misconception_scores FROM clm_state WHERE learner_id = ?",
                ("learner-2",),
            ).fetchall()
        assert len(rows) == 1
        concept, mastery, miscs, severity, scores = rows[0]
        assert concept == "arrays_two_pointer"
        # Newer row supplies the scalar state...
        assert mastery == 0.60
        assert severity == "low"
        # ...while misconception sets are unioned and strengths take the max.
        assert set(__import__("json").loads(miscs)) == {"ARR-02", "ARR-03"}
        assert __import__("json").loads(scores) == {"ARR-02": 70, "ARR-03": 20}

    def test_migration_is_idempotent(self, tmp_path):
        db = str(tmp_path / "migrate_twice.db")
        init_db(db)
        _insert_clm_row(
            db, "learner-3", "arrays/two-pointer", 0.5, "[]",
            "low", 0.5, "{}", "2026-01-01T00:00:00+00:00",
        )
        init_db(db)
        init_db(db)
        record = get_learner_concept("learner-3", "arrays_two_pointer", db_path=db)
        assert record is not None
        assert record["concept"] == "arrays_two_pointer"


class TestEvidenceKeyFolding:
    def test_logging_with_alias_stores_canonical_key(self, tmp_path):
        db = str(tmp_path / "evidence.db")
        log_code_error(
            learner_id="learner-e",
            concept="arrays/two-pointer",
            misconception_id="ARR-02",
            error_signature="IndexError at arr[left]",
            retry_count=2,
            db_path=db,
        )
        events = get_recent_evidence("learner-e", "arrays_two_pointer", db_path=db)
        assert len(events) == 1
        assert events[0]["concept"] == "arrays_two_pointer"

        # Reading through the alias finds the same row.
        assert len(get_recent_evidence("learner-e", "arrays/two-pointer", db_path=db)) == 1

    def test_legacy_evidence_rows_are_folded_on_init(self, tmp_path):
        db = str(tmp_path / "evidence_legacy.db")
        init_evidence_db(db)
        with sqlite3.connect(db) as conn:
            conn.execute(
                "INSERT INTO evidence_events (learner_id, concept, evidence_type, "
                "misconception_id, payload, is_resolved, score_applied, timestamp) "
                "VALUES (?, ?, ?, ?, ?, 0, 1, ?)",
                (
                    "learner-old",
                    "arrays/two-pointer",
                    "code_error",
                    "ARR-02",
                    '{"retry_count": 2}',
                    "2026-01-01T00:00:00+00:00",
                ),
            )
            conn.commit()

        init_evidence_db(db)  # migration runs here

        events = get_recent_evidence("learner-old", "arrays_two_pointer", db_path=db)
        assert len(events) == 1
        assert events[0]["concept"] == "arrays_two_pointer"

    def test_update_accepts_alias_and_writes_canonical_state(self, tmp_path):
        db = str(tmp_path / "evidence_update.db")
        log_code_error(
            learner_id="learner-u",
            concept="arrays/two-pointer",
            misconception_id="ARR-02",
            error_signature="off-by-one",
            retry_count=3,
            db_path=db,
        )
        state = update_clm_from_evidence(
            "learner-u", "arrays/two-pointer", db_path=db
        )
        assert state is not None
        assert state["concept"] == "arrays_two_pointer"
        assert get_learner_concept("learner-u", "arrays_two_pointer", db_path=db) is not None


class TestWriteEndpointsRejectUnknownConcepts:
    @pytest.fixture
    def client(self, isolated_db):
        return TestClient(app)

    def test_session_returns_400_for_unknown_concept(self, client, isolated_db):
        response = client.post(
            "/session",
            json={
                "learner_id": "api-learner",
                "concept": "graphs",
                "problem": "Find the shortest path in a grid with BFS",
            },
        )
        assert response.status_code == 400
        assert "graphs" in response.json()["detail"]
        assert "arrays_two_pointer" in response.json()["detail"]

    def test_chat_evidence_returns_400_for_unknown_concept(self, client, isolated_db):
        response = client.post(
            "/evidence/chat",
            json={
                "learner_id": "api-learner",
                "concept": "graphs",
                "user_prompt": "why does BFS use a queue?",
                "misconception_id": "ARR-02",
            },
        )
        assert response.status_code == 400
        assert "graphs" in response.json()["detail"]

    def test_chat_evidence_requires_a_concept(self, client, isolated_db):
        response = client.post(
            "/evidence/chat",
            json={
                "learner_id": "api-learner",
                "concept": "   ",
                "user_prompt": "why?",
            },
        )
        assert response.status_code == 400
        assert "concept is required" in response.json()["detail"].lower()

    def test_hesitation_evidence_returns_400_for_unknown_concept(self, client, isolated_db):
        response = client.post(
            "/evidence/hesitation",
            json={
                "learner_id": "api-learner",
                "concept": "trees",
                "event_type": "dwell",
                "step_index": 0,
                "dwell_time_ms": 1200,
            },
        )
        assert response.status_code == 400

    def test_quiz_generate_returns_400_for_unknown_concept(self, client, isolated_db):
        response = client.post(
            "/quiz/generate",
            json={
                "learner_id": "api-learner",
                "concept": "heaps",
                "problem": "merge k sorted lists",
            },
        )
        assert response.status_code == 400

    def test_test_start_returns_400_for_unknown_concept(self, client, isolated_db):
        response = client.post(
            "/test/start",
            json={
                "learner_id": "api-learner",
                "concept": "heaps",
                "problem": "merge k sorted lists",
            },
        )
        assert response.status_code == 400

    def test_chat_evidence_accepts_the_slash_alias_and_stores_canonical(
        self, client, isolated_db
    ):
        response = client.post(
            "/evidence/chat",
            json={
                "learner_id": "api-alias-learner",
                "concept": "arrays/two-pointer",
                "message_id": "m1",
                "user_prompt": "why do we move left instead of right?",
                "misconception_id": "ARR-02",
                "misconception_delta": 10,
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["clm_state"]["concept"] == "arrays_two_pointer"
        assert get_learner_concept(
            "api-alias-learner", "arrays_two_pointer", db_path=isolated_db
        ) is not None

    def test_unknown_concept_never_creates_a_row(self, client, isolated_db):
        client.post(
            "/evidence/chat",
            json={
                "learner_id": "api-learner",
                "concept": "graphs",
                "user_prompt": "BFS?",
                "misconception_id": "ARR-02",
            },
        )
        with sqlite3.connect(isolated_db) as conn:
            rows = conn.execute(
                "SELECT concept FROM clm_state WHERE learner_id = ?", ("api-learner",)
            ).fetchall()
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            events = (
                conn.execute(
                    "SELECT concept FROM evidence_events WHERE learner_id = ?",
                    ("api-learner",),
                ).fetchall()
                if "evidence_events" in tables
                else []
            )
        assert rows == []
        assert events == []
