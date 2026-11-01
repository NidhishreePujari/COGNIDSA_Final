"""Unit tests for Misconception Severity Score (MSS) Engine mss_engine.py."""

from datetime import datetime, timedelta, timezone
import pytest

from clm_store import init_db, upsert_learner_concept
from mss_engine import (
    DEFAULT_WEIGHTS,
    compute_mss,
    get_adaptation_context,
    priority_score,
    severity_band
)


@pytest.fixture
def temp_db(tmp_path):
    """Fixture providing an isolated SQLite database path for testing."""
    db_file = str(tmp_path / "test_mss.db")
    init_db(db_file)
    return db_file


def test_compute_mss_hand_calculated_examples():
    """Test compute_mss against precise hand-calculated examples."""
    # Hand-calculated Example 1:
    # w1=0.35, w2=0.30, w3=0.20, w4=0.15
    # Ce=1.0, Qe=0.5, Che=0.5, Vh=0.0
    # Expected MSS = 0.35(1.0) + 0.30(0.5) + 0.20(0.5) + 0.15(0.0) = 0.35 + 0.15 + 0.10 + 0 = 0.60
    ev1 = {
        "code_error": 1.0,
        "quiz_error": 0.5,
        "chat_confusion": 0.5,
        "viz_hesitation": 0.0
    }
    assert compute_mss(ev1) == pytest.approx(0.60)

    # Hand-calculated Example 2 (Custom Weights):
    # w1=0.40, w2=0.20, w3=0.20, w4=0.20
    # Ce=0.5, Qe=1.0, Che=0.0, Vh=1.0
    # Expected MSS = 0.40(0.5) + 0.20(1.0) + 0.20(0.0) + 0.20(1.0) = 0.20 + 0.20 + 0.00 + 0.20 = 0.60
    custom_weights = {
        "code_error": 0.40,
        "quiz_error": 0.20,
        "chat_confusion": 0.20,
        "viz_hesitation": 0.20
    }
    ev2 = {
        "code_error": 0.5,
        "quiz_error": 1.0,
        "chat_confusion": 0.0,
        "viz_hesitation": 1.0
    }
    assert compute_mss(ev2, weights=custom_weights) == pytest.approx(0.60)

    # Hand-calculated Example 3 (Single schema evidence event):
    # Code error with 3 retries -> Ce = 3/3 = 1.0 -> MSS = 0.35 * 1.0 = 0.35
    ev3 = {
        "evidence_type": "code_error",
        "retry_count": 3
    }
    assert compute_mss(ev3) == pytest.approx(0.35)


def test_severity_band_boundaries():
    """Test severity_band exact boundary thresholds (0.33 vs 0.34, 0.66 vs 0.67)."""
    assert severity_band(0.00) == "low"
    assert severity_band(0.20) == "low"
    assert severity_band(0.33) == "low"

    assert severity_band(0.34) == "moderate"
    assert severity_band(0.50) == "moderate"
    assert severity_band(0.66) == "moderate"

    assert severity_band(0.67) == "high"
    assert severity_band(0.85) == "high"
    assert severity_band(1.00) == "high"


def test_priority_score_competing_concepts(temp_db):
    """Test priority_score comparison across 2 competing concepts for a learner."""
    learner_id = "learner_compete_01"

    # Concept 1: High severity, shared misconception "REC-01", recent
    upsert_learner_concept(
        learner_id=learner_id,
        concept="recursion",
        mastery=0.20,
        misconceptions=["REC-01", "ARR-01"],
        severity="high",
        confidence=0.30,
        db_path=temp_db
    )

    # Concept 2: Low severity, unique misconception "SORT-01", lower urgency
    upsert_learner_concept(
        learner_id=learner_id,
        concept="sorting",
        mastery=0.80,
        misconceptions=["SORT-01"],
        severity="low",
        confidence=0.90,
        db_path=temp_db
    )

    # Concept 3: Contains shared "ARR-01" to boost cross-algorithm frequency
    upsert_learner_concept(
        learner_id=learner_id,
        concept="arrays_two_pointer",
        mastery=0.40,
        misconceptions=["ARR-01"],
        severity="moderate",
        confidence=0.50,
        db_path=temp_db
    )

    p_recursion = priority_score(learner_id, "recursion", db_path=temp_db)
    p_sorting = priority_score(learner_id, "sorting", db_path=temp_db)

    # Priority of recursion should be significantly higher than sorting
    assert p_recursion > p_sorting


def test_get_adaptation_context_low_moderate_high(temp_db):
    """Test get_adaptation_context output dict structure and values for Low, Moderate, High cases."""
    learner_id = "learner_ctx_01"

    # Test Low Severity Case (MSS <= 0.33)
    ctx_low = get_adaptation_context(learner_id, "recursion", db_path=temp_db, override_mss=0.20)
    assert ctx_low == {
        "severity": "low",
        "mss": 0.20,
        "pacing_multiplier": 1.0,
        "explanation_depth": "brief",
        "emphasis": ["standard"],
        "hint_style": "minimal"
    }

    # Test Moderate Severity Case (0.34 <= MSS <= 0.66)
    ctx_mod = get_adaptation_context(learner_id, "recursion", db_path=temp_db, override_mss=0.50)
    assert ctx_mod == {
        "severity": "moderate",
        "mss": 0.50,
        "pacing_multiplier": 0.75,
        "explanation_depth": "medium",
        "emphasis": ["call_stack_panel"],
        "hint_style": "guided"
    }

    # Test High Severity Case (MSS >= 0.67)
    ctx_high = get_adaptation_context(learner_id, "arrays_two_pointer", db_path=temp_db, override_mss=0.85)
    assert ctx_high == {
        "severity": "high",
        "mss": 0.85,
        "pacing_multiplier": 0.50,
        "explanation_depth": "extended",
        "emphasis": ["pointer_track", "variable_inspector", "step_breakdown"],
        "hint_style": "scaffolded"
    }
