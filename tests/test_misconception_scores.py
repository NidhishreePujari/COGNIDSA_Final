"""Per-misconception strength percentages: math, CLM persistence and API.

The strength is a 0-100 percentage. A single LLM-guided adjustment is clamped
to +/-35 points and can never be 0. A decrease that reaches 0 removes the
misconception instead of displaying "0%".
"""

import sqlite3
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clm_store import get_learner_concept, init_db, upsert_learner_concept
from evidence_logger import (
    init_evidence_db,
    log_chat_confusion,
    resolve_chat_confusions,
    update_clm_from_evidence,
)
from misconception_math import MAX_DELTA, apply_delta, clamp_delta
from server import app


def _seed(db: str, mastery: float = 0.75) -> None:
    upsert_learner_concept(
        learner_id="score-learner",
        concept="recursion",
        mastery=mastery,
        misconceptions=[],
        severity="low",
        confidence=0.5,
        db_path=db,
    )


def test_legacy_database_backfills_percentages(tmp_path):
    db = str(tmp_path / "legacy.db")
    with sqlite3.connect(db) as conn:
        conn.execute(
            """
            CREATE TABLE clm_state (
                learner_id TEXT NOT NULL,
                concept TEXT NOT NULL,
                mastery REAL NOT NULL,
                misconceptions TEXT NOT NULL,
                severity TEXT NOT NULL,
                confidence REAL NOT NULL,
                last_updated TIMESTAMP NOT NULL,
                PRIMARY KEY (learner_id, concept)
            )
            """
        )
        conn.execute(
            """
            INSERT INTO clm_state
                (learner_id, concept, mastery, misconceptions, severity, confidence, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "legacy-learner",
                "recursion",
                0.4,
                '["REC-01"]',
                "high",
                0.6,
                "2026-01-01T00:00:00+00:00",
            ),
        )
        conn.commit()

    record = get_learner_concept("legacy-learner", "recursion", db_path=db)
    assert record["misconception_scores"] == {"REC-01": 35}


def test_delta_is_bounded_and_never_zero():
    assert clamp_delta(999) == MAX_DELTA
    assert clamp_delta(-999) == -MAX_DELTA
    assert clamp_delta(0, severity="high") == 28
    assert clamp_delta(0, severity_weight=0.6) == 21
    assert clamp_delta(0, direction=-1) == -20
    assert clamp_delta(0, severity="very_high", direction=-1) == -35


def test_apply_delta_clamps_and_removes_zero():
    assert apply_delta({}, "REC-01", 35) == {"REC-01": 35}
    assert apply_delta({"REC-01": 95}, "REC-01", 35) == {"REC-01": 100}
    assert apply_delta({"REC-01": 10}, "REC-01", -35) == {}
    assert apply_delta(
        {"REC-01": 100}, "REC-01", 0, severity="very_high"
    ) == {"REC-01": 100}


def test_detection_increases_then_resolution_decreases(tmp_path):
    db = str(tmp_path / "scores.db")
    init_db(db)
    init_evidence_db(db)
    _seed(db)

    log_chat_confusion(
        learner_id="score-learner",
        concept="recursion",
        message_id="m1",
        user_prompt="Why does recursion never stop?",
        misconception_id="REC-01",
        severity="high",
        severity_weight=0.8,
        misconception_delta=28,
        db_path=db,
    )
    state = update_clm_from_evidence("score-learner", "recursion", db_path=db)
    assert state["misconception_scores"] == {"REC-01": 28}
    assert state["misconceptions"] == ["REC-01"]

    # Re-running the update must not apply the same delta twice.
    state_again = update_clm_from_evidence("score-learner", "recursion", db_path=db)
    assert state_again["misconception_scores"] == {"REC-01": 28}

    # A partial decrease lowers the percentage but keeps the misconception.
    resolve_chat_confusions("score-learner", "recursion", delta=-10, db_path=db)
    state_partial = update_clm_from_evidence("score-learner", "recursion", db_path=db)
    assert state_partial["misconception_scores"] == {"REC-01": 18}
    assert "REC-01" in state_partial["misconceptions"]
    assert state_partial["mastery"] > state["mastery"]

    # A further decrease that reaches 0 removes it rather than storing 0%.
    resolve_chat_confusions(
        "score-learner",
        "recursion",
        delta=-35,
        misconception_id="REC-01",
        db_path=db,
    )
    state_clear = update_clm_from_evidence("score-learner", "recursion", db_path=db)
    assert state_clear["misconception_scores"] == {}
    assert state_clear["misconceptions"] == []
    assert state_clear["mastery"] > state_partial["mastery"]


def test_negative_llm_delta_lowers_the_score(tmp_path):
    db = str(tmp_path / "negative.db")
    init_db(db)
    init_evidence_db(db)
    _seed(db)

    log_chat_confusion(
        learner_id="score-learner",
        concept="recursion",
        message_id="m-up",
        user_prompt="Why does recursion never stop?",
        misconception_id="REC-01",
        severity="high",
        severity_weight=0.8,
        misconception_delta=30,
        db_path=db,
    )
    first = update_clm_from_evidence("score-learner", "recursion", db_path=db)
    assert first["misconception_scores"] == {"REC-01": 30}

    log_chat_confusion(
        learner_id="score-learner",
        concept="recursion",
        message_id="m-down",
        user_prompt="So the base case is what stops the recursion, right?",
        misconception_id="REC-01",
        severity="low",
        severity_weight=0.4,
        misconception_delta=-12,
        db_path=db,
    )
    second = update_clm_from_evidence("score-learner", "recursion", db_path=db)
    assert second["misconception_scores"] == {"REC-01": 18}
    assert second["mastery"] > first["mastery"]


def test_negative_delta_without_existing_score_stays_clear(tmp_path):
    db = str(tmp_path / "negative-fresh.db")
    init_db(db)
    init_evidence_db(db)
    _seed(db)

    log_chat_confusion(
        learner_id="score-learner",
        concept="recursion",
        message_id="m-fresh-down",
        user_prompt="The base case is what stops it, right?",
        misconception_id="REC-01",
        severity="low",
        severity_weight=0.4,
        misconception_delta=-12,
        db_path=db,
    )
    state = update_clm_from_evidence("score-learner", "recursion", db_path=db)
    assert state["misconception_scores"] == {}
    assert state["misconceptions"] == []


def test_zero_llm_delta_is_replaced_by_severity_magnitude(tmp_path):
    db = str(tmp_path / "zero.db")
    init_db(db)
    init_evidence_db(db)
    _seed(db)

    log_chat_confusion(
        learner_id="score-learner",
        concept="recursion",
        message_id="m-zero",
        user_prompt="I do not understand the base case.",
        misconception_id="REC-01",
        severity="medium",
        severity_weight=0.6,
        misconception_delta=0,
        db_path=db,
    )
    state = update_clm_from_evidence("score-learner", "recursion", db_path=db)
    assert state["misconception_scores"]["REC-01"] == 21


def test_dynamic_misconception_label_gets_a_percentage(tmp_path):
    db = str(tmp_path / "dynamic.db")
    init_db(db)
    init_evidence_db(db)
    _seed(db)

    label = "stack frames share local state"
    log_chat_confusion(
        learner_id="score-learner",
        concept="recursion",
        message_id="m-dynamic",
        user_prompt="Do all recursive calls share the same local variable?",
        misconception_id=label,
        severity="high",
        severity_weight=0.8,
        misconception_delta=28,
        db_path=db,
    )
    state = update_clm_from_evidence("score-learner", "recursion", db_path=db)
    assert state["misconception_scores"][label] == 28
    assert label in state["misconceptions"]


def test_evidence_endpoint_accepts_and_clamps_delta(tmp_path):
    db = str(tmp_path / "api.db")
    init_db(db)
    init_evidence_db(db)
    _seed(db)
    client = TestClient(app)

    response = client.post(
        "/evidence/chat",
        json={
            "learner_id": "score-learner",
            "concept": "recursion",
            "message_id": "api-1",
            "user_prompt": "Why does it never stop?",
            "misconception_id": "REC-01",
            "misconception_delta": 999,
            "db_path": db,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["clm_state"]["misconception_scores"]["REC-01"] == MAX_DELTA


def test_chat_ask_negative_delta_weakens_score(tmp_path):
    db = str(tmp_path / "ask.db")
    init_db(db)
    init_evidence_db(db)
    _seed(db)
    client = TestClient(app)

    client.post(
        "/evidence/chat",
        json={
            "learner_id": "score-learner",
            "concept": "recursion",
            "message_id": "seed-up",
            "user_prompt": "Why does it never stop?",
            "misconception_id": "REC-01",
            "misconception_delta": 30,
            "db_path": db,
        },
    )

    with patch("server.generate_tutor_answer", return_value="Good question."), \
         patch("server.classify_misconception_structured") as mock_classifier:
        mock_classifier.return_value = {
            "misconception_id": "REC-01",
            "severity": "low",
            "severity_weight": 0.4,
            "misconception_delta": -12,
            "rationale": "The learner now sees the base case.",
        }
        response = client.post(
            "/chat/ask",
            json={
                "problem": "Recursion",
                "user_prompt": "So the base case stops it, right?",
                "step_index": 1,
                "learner_id": "score-learner",
                "concept": "recursion",
                "db_path": db,
            },
        )

    assert response.status_code == 200
    data = response.json()
    assert data["misconception_delta"] == -12
    state = get_learner_concept("score-learner", "recursion", db_path=db)
    assert state["misconception_scores"]["REC-01"] == 18


def test_classifier_clamps_llm_delta_to_35():
    mock_response = MagicMock()
    mock_response.content = (
        '{"misconception_id": "REC-01", "severity": "very_high", '
        '"misconception_delta": 999, "rationale": "missing base case"}'
    )
    with patch("dsa_visualizer.tutor.get_structured_classifier_llm") as mock_get_llm:
        mock_instance = MagicMock()
        mock_instance.invoke.return_value = mock_response
        mock_get_llm.return_value = mock_instance

        from dsa_visualizer.tutor import classify_misconception_structured

        result = classify_misconception_structured(
            problem="Recursion",
            user_prompt="Why does it never stop without a base case?",
        )

    assert result["misconception_id"] == "REC-01"
    assert result["misconception_delta"] == MAX_DELTA


def test_classifier_defaults_delta_from_severity_when_missing():
    mock_response = MagicMock()
    mock_response.content = (
        '{"misconception_id": "REC-01", "severity": "high", '
        '"rationale": "missing base case"}'
    )
    with patch("dsa_visualizer.tutor.get_structured_classifier_llm") as mock_get_llm:
        mock_instance = MagicMock()
        mock_instance.invoke.return_value = mock_response
        mock_get_llm.return_value = mock_instance

        from dsa_visualizer.tutor import classify_misconception_structured

        result = classify_misconception_structured(
            problem="Recursion",
            user_prompt="Why does it never stop without a base case?",
        )

    assert result["misconception_id"] == "REC-01"
    # REC-01 is rated "very_high" in taxonomy (infinite recursion),
    # so the severity floor lifts "high" -> "very_high" (magnitude 35).
    assert result["misconception_delta"] == 35


def test_classifier_sound_question_has_zero_delta():
    mock_response = MagicMock()
    mock_response.content = (
        '{"misconception_id": "NONE", "severity": "none", '
        '"misconception_delta": 0, "rationale": "sound question"}'
    )
    with patch("dsa_visualizer.tutor.get_structured_classifier_llm") as mock_get_llm:
        mock_instance = MagicMock()
        mock_instance.invoke.return_value = mock_response
        mock_get_llm.return_value = mock_instance

        from dsa_visualizer.tutor import classify_misconception_structured

        result = classify_misconception_structured(
            problem="Recursion",
            user_prompt="Does the base case stop the recursion?",
        )

    assert result["misconception_id"] is None
    assert result["misconception_delta"] == 0
