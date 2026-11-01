"""Unit tests for Cognitive Learner Model (CLM) Storage module clm_store.py."""

from datetime import datetime, timedelta, timezone
import pytest
import sqlite3
import json

from clm_store import (
    get_learner_concept,
    upsert_learner_concept,
    list_concepts_for_learner,
    apply_decay,
    init_db
)


@pytest.fixture
def temp_db(tmp_path):
    """Fixture providing an isolated SQLite database path for testing."""
    db_file = str(tmp_path / "test_clm.db")
    init_db(db_file)
    return db_file


def test_insert_and_get(temp_db):
    """Test inserting a learner concept record and retrieving it."""
    learner_id = "learner_001"
    concept = "recursion"
    mastery = 0.75
    misconceptions = ["REC-01", "REC-02"]
    severity = "moderate"
    confidence = 0.80

    upsert_learner_concept(
        learner_id=learner_id,
        concept=concept,
        mastery=mastery,
        misconceptions=misconceptions,
        severity=severity,
        confidence=confidence,
        db_path=temp_db
    )

    record = get_learner_concept(learner_id, concept, db_path=temp_db)
    assert record is not None
    assert record["learner_id"] == learner_id
    assert record["concept"] == concept
    assert record["mastery"] == pytest.approx(0.75)
    assert record["misconceptions"] == ["REC-01", "REC-02"]
    assert record["severity"] == "moderate"
    assert record["confidence"] == pytest.approx(0.80)
    assert "last_updated" in record


def test_upsert_update(temp_db):
    """Test updating an existing concept record via upsert_learner_concept."""
    learner_id = "learner_001"
    concept = "sorting"

    # Initial Insert
    upsert_learner_concept(
        learner_id=learner_id,
        concept=concept,
        mastery=0.40,
        misconceptions=["SORT-01"],
        severity="high",
        confidence=0.50,
        db_path=temp_db
    )

    rec1 = get_learner_concept(learner_id, concept, db_path=temp_db)
    assert rec1["mastery"] == pytest.approx(0.40)
    assert rec1["severity"] == "high"

    # Update record
    upsert_learner_concept(
        learner_id=learner_id,
        concept=concept,
        mastery=0.85,
        misconceptions=[],
        severity="low",
        confidence=0.90,
        db_path=temp_db
    )

    rec2 = get_learner_concept(learner_id, concept, db_path=temp_db)
    assert rec2["mastery"] == pytest.approx(0.85)
    assert rec2["misconceptions"] == []
    assert rec2["severity"] == "low"
    assert rec2["confidence"] == pytest.approx(0.90)


def test_list_concepts_for_learner(temp_db):
    """Test listing all stored concepts for a specific learner."""
    learner_id = "learner_multi"

    upsert_learner_concept(
        learner_id=learner_id,
        concept="recursion",
        mastery=0.6,
        misconceptions=["REC-03"],
        severity="moderate",
        confidence=0.7,
        db_path=temp_db
    )

    upsert_learner_concept(
        learner_id=learner_id,
        concept="sorting",
        mastery=0.9,
        misconceptions=[],
        severity="low",
        confidence=0.95,
        db_path=temp_db
    )

    concepts = list_concepts_for_learner(learner_id, db_path=temp_db)
    assert len(concepts) == 2
    concept_names = [c["concept"] for c in concepts]
    assert "recursion" in concept_names
    assert "sorting" in concept_names


def test_apply_decay_default(temp_db):
    """Test applying default linear decay to a record backdated 10 days."""
    learner_id = "learner_decay"
    concept = "arrays_two_pointer"

    # Insert initial record
    upsert_learner_concept(
        learner_id=learner_id,
        concept=concept,
        mastery=0.80,
        misconceptions=["ARR-01"],
        severity="moderate",
        confidence=0.90,
        db_path=temp_db
    )

    # Manually backdate last_updated in DB by 10 days
    ten_days_ago = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    with sqlite3.connect(temp_db) as conn:
        conn.execute(
            "UPDATE clm_state SET last_updated = ? WHERE learner_id = ? AND concept = ?",
            (ten_days_ago, learner_id, concept)
        )
        conn.commit()

    # Apply default linear decay (0.05 confidence per day, 0.025 mastery per day -> 10 days = -0.5 conf, -0.25 mastery)
    apply_decay(learner_id, concept, db_path=temp_db)

    decayed = get_learner_concept(learner_id, concept, db_path=temp_db)
    assert decayed["confidence"] == pytest.approx(0.40, abs=0.01)
    assert decayed["mastery"] == pytest.approx(0.55, abs=0.01)


def test_apply_decay_custom(temp_db):
    """Test applying decay with a custom injectable decay function."""
    learner_id = "learner_custom_decay"
    concept = "recursion"

    upsert_learner_concept(
        learner_id=learner_id,
        concept=concept,
        mastery=1.0,
        misconceptions=[],
        severity="low",
        confidence=1.0,
        db_path=temp_db
    )

    # Custom decay function: halves mastery and confidence regardless of time
    custom_fn = lambda m, c, elapsed: (m * 0.5, c * 0.5)

    apply_decay(learner_id, concept, decay_fn=custom_fn, db_path=temp_db)

    record = get_learner_concept(learner_id, concept, db_path=temp_db)
    assert record["mastery"] == pytest.approx(0.50)
    assert record["confidence"] == pytest.approx(0.50)


def test_invalid_inputs(temp_db):
    """Test input validation for invalid concept, mastery, confidence, severity, and misconception IDs."""
    learner_id = "learner_err"

    # Invalid concept
    with pytest.raises(ValueError, match="Invalid concept"):
        upsert_learner_concept(learner_id, "dynamic_programming", 0.5, [], "low", 0.5, db_path=temp_db)

    # Invalid mastery (> 1.0)
    with pytest.raises(ValueError, match="mastery must be a float"):
        upsert_learner_concept(learner_id, "recursion", 1.5, [], "low", 0.5, db_path=temp_db)

    # Invalid confidence (< 0.0)
    with pytest.raises(ValueError, match="confidence must be a float"):
        upsert_learner_concept(learner_id, "recursion", 0.5, [], "low", -0.2, db_path=temp_db)

    # Invalid severity
    with pytest.raises(ValueError, match="Invalid severity"):
        upsert_learner_concept(learner_id, "sorting", 0.5, [], "critical", 0.5, db_path=temp_db)

    # Unknown misconception ID
    with pytest.raises(ValueError, match="Unknown or invalid misconception_id"):
        upsert_learner_concept(learner_id, "recursion", 0.5, ["UNKNOWN-99"], "low", 0.5, db_path=temp_db)


def test_seeded_sample_learner_records(temp_db):
    """Seed sample learner records for manual inspection and verification."""
    samples = [
        {
            "learner_id": "alice_uuid_101",
            "concept": "recursion",
            "mastery": 0.85,
            "misconceptions": ["REC-01"],
            "severity": "low",
            "confidence": 0.90
        },
        {
            "learner_id": "alice_uuid_101",
            "concept": "sorting",
            "mastery": 0.45,
            "misconceptions": ["SORT-01", "SORT-02"],
            "severity": "high",
            "confidence": 0.60
        },
        {
            "learner_id": "bob_uuid_202",
            "concept": "arrays_two_pointer",
            "mastery": 0.30,
            "misconceptions": ["ARR-01", "ARR-02", "ARR-03"],
            "severity": "high",
            "confidence": 0.40
        },
        {
            "learner_id": "charlie_uuid_303",
            "concept": "recursion",
            "mastery": 0.95,
            "misconceptions": [],
            "severity": "low",
            "confidence": 0.98
        }
    ]

    for item in samples:
        upsert_learner_concept(
            learner_id=item["learner_id"],
            concept=item["concept"],
            mastery=item["mastery"],
            misconceptions=item["misconceptions"],
            severity=item["severity"],
            confidence=item["confidence"],
            db_path=temp_db
        )

    alice_records = list_concepts_for_learner("alice_uuid_101", db_path=temp_db)
    assert len(alice_records) == 2

    bob_records = list_concepts_for_learner("bob_uuid_202", db_path=temp_db)
    assert len(bob_records) == 1
    assert bob_records[0]["misconceptions"] == ["ARR-01", "ARR-02", "ARR-03"]

    charlie_records = list_concepts_for_learner("charlie_uuid_303", db_path=temp_db)
    assert len(charlie_records) == 1
    assert charlie_records[0]["mastery"] == pytest.approx(0.95)
