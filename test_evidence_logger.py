"""Unit tests for Evidence Logger module evidence_logger.py."""

from datetime import datetime, timezone
import pytest
import sqlite3
import json

from clm_store import get_learner_concept, init_db, upsert_learner_concept
from evidence_logger import (
    evaluate_hesitation_heuristic,
    get_recent_evidence,
    init_evidence_db,
    log_chat_confusion,
    log_code_error,
    log_quiz_error,
    log_viz_hesitation,
    set_chat_resolution,
    update_clm_from_evidence
)


@pytest.fixture
def temp_db(tmp_path):
    """Fixture providing an isolated SQLite database path for evidence logger tests."""
    db_file = str(tmp_path / "test_evidence.db")
    init_db(db_file)
    init_evidence_db(db_file)
    return db_file


def test_log_code_error(temp_db):
    """Test log_code_error writing correctly to evidence_events table."""
    row_id = log_code_error(
        learner_id="learner_ev_01",
        concept="recursion",
        misconception_id="REC-01",
        error_signature="RecursionError: maximum recursion depth exceeded",
        retry_count=3,
        execution_phase="codegen_retry",
        db_path=temp_db
    )
    assert row_id > 0

    events = get_recent_evidence("learner_ev_01", "recursion", db_path=temp_db)
    assert len(events) == 1
    ev = events[0]
    assert ev["evidence_type"] == "code_error"
    assert ev["misconception_id"] == "REC-01"
    assert ev["payload"]["retry_count"] == 3
    assert ev["payload"]["error_signature"] == "RecursionError: maximum recursion depth exceeded"


def test_log_quiz_error(temp_db):
    """Test log_quiz_error writing correctly to evidence_events table."""
    row_id = log_quiz_error(
        learner_id="learner_ev_01",
        concept="sorting",
        misconception_id="SORT-01",
        quiz_id="quiz_sort_101",
        question_id="q1",
        selected_option="A",
        correct_option="C",
        response_time_ms=4500,
        db_path=temp_db
    )
    assert row_id > 0

    events = get_recent_evidence("learner_ev_01", "sorting", db_path=temp_db)
    assert len(events) == 1
    ev = events[0]
    assert ev["evidence_type"] == "quiz_error"
    assert ev["misconception_id"] == "SORT-01"
    assert ev["payload"]["selected_option"] == "A"
    assert ev["payload"]["correct_option"] == "C"


def test_log_chat_confusion_and_resolution(temp_db):
    """Test log_chat_confusion writing and set_chat_resolution updating resolution status."""
    row_id = log_chat_confusion(
        learner_id="learner_ev_01",
        concept="arrays_two_pointer",
        message_id="msg_001",
        user_prompt="Why does the pointer cross left > right?",
        confusion_category="conceptual_gap",
        misconception_id="ARR-01",
        sentiment_score=-0.7,
        is_resolved=False,
        step_index=3,
        db_path=temp_db
    )

    events = get_recent_evidence("learner_ev_01", "arrays_two_pointer", db_path=temp_db)
    assert len(events) == 1
    assert events[0]["is_resolved"] is False

    # Mark resolved
    set_chat_resolution(row_id, is_resolved=True, db_path=temp_db)

    events_after = get_recent_evidence("learner_ev_01", "arrays_two_pointer", db_path=temp_db)
    assert events_after[0]["is_resolved"] is True


def test_log_viz_hesitation(temp_db):
    """Test log_viz_hesitation writing correctly to evidence_events table."""
    row_id = log_viz_hesitation(
        learner_id="learner_ev_01",
        concept="recursion",
        event_type="pause",
        step_index=5,
        dwell_time_ms=4200,
        misconception_id="REC-02",
        interaction_sequence=["step", "step", "pause"],
        db_path=temp_db
    )
    assert row_id > 0

    events = get_recent_evidence("learner_ev_01", "recursion", db_path=temp_db)
    assert len(events) == 1
    ev = events[0]
    assert ev["evidence_type"] == "viz_hesitation"
    assert ev["payload"]["dwell_time_ms"] == 4200
    assert ev["payload"]["step_index"] == 5


def test_evaluate_hesitation_heuristic():
    """Test evaluate_hesitation_heuristic threshold logic."""
    # Pause under threshold (2000ms < 3000ms) -> False
    assert evaluate_hesitation_heuristic("pause", dwell_time_ms=2000) is False

    # Pause over threshold (4000ms > 3000ms) -> True
    assert evaluate_hesitation_heuristic("pause", dwell_time_ms=4000) is True

    # Replay count >= 2 -> True
    assert evaluate_hesitation_heuristic("replay", dwell_time_ms=500, replay_count=2) is True
    assert evaluate_hesitation_heuristic("replay", dwell_time_ms=500, replay_count=1) is False

    # Step back count >= 2 -> True
    assert evaluate_hesitation_heuristic("step_back", dwell_time_ms=200, step_back_count=2) is True
    assert evaluate_hesitation_heuristic("step_back", dwell_time_ms=200, step_back_count=1) is False


def test_update_clm_from_evidence(temp_db):
    """Test update_clm_from_evidence pulling recent evidence and updating CLM record."""
    learner_id = "learner_clm_update"
    concept = "recursion"

    # Seed initial CLM record
    upsert_learner_concept(
        learner_id=learner_id,
        concept=concept,
        mastery=0.80,
        misconceptions=[],
        severity="low",
        confidence=0.85,
        db_path=temp_db
    )

    # Log 3 code error retries and high hesitation
    log_code_error(
        learner_id=learner_id,
        concept=concept,
        misconception_id="REC-01",
        error_signature="RecursionError",
        retry_count=3,
        db_path=temp_db
    )

    log_viz_hesitation(
        learner_id=learner_id,
        concept=concept,
        event_type="pause",
        step_index=4,
        dwell_time_ms=6000,
        misconception_id="REC-01",
        db_path=temp_db
    )

    # Update CLM from evidence
    updated_record = update_clm_from_evidence(learner_id, concept, db_path=temp_db)

    assert updated_record is not None
    assert updated_record["severity"] in ["moderate", "high"]
    assert "REC-01" in updated_record["misconceptions"]
    # Mastery should drop from 0.80 due to high evidence severity
    assert updated_record["mastery"] < 0.80
