"""
CogniDSA - Test Suite for Option A Structured Misconception Classifier
---------------------------------------------------------------------
Verifies:
  1. Structured diagnostic classification (ARR-03, REC-01, etc.)
  2. Severity calibration and weight mapping
  3. Clean / sound question rejection (misconception_id=None, severity=none)
  4. Graceful offline fallback to local taxonomy signatures
  5. FastAPI /chat/ask integration with CLM evidence and severity capture
"""

import os
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from dsa_visualizer.tutor import (
    classify_misconception_structured,
    classify_question_misconception,
    VALID_MISCONCEPTION_IDS,
    VALID_SEVERITIES,
    SEVERITY_WEIGHT_MAP,
)
from server import app
from clm_store import init_db, get_learner_concept
from evidence_logger import init_evidence_db, get_recent_evidence


@pytest.fixture
def test_db_path(tmp_path):
    """Provide an isolated SQLite database path for testing."""
    db_file = str(tmp_path / "test_clm_structured.db")
    init_db(db_file)
    init_evidence_db(db_file)
    return db_file


def test_taxonomy_and_severity_contract():
    """Verify that canonical taxonomy IDs and severity weights match contract."""
    assert "ARR-03" in VALID_MISCONCEPTION_IDS
    assert "REC-01" in VALID_MISCONCEPTION_IDS
    assert "NONE" in VALID_MISCONCEPTION_IDS
    assert SEVERITY_WEIGHT_MAP["very_high"] == 1.0
    assert SEVERITY_WEIGHT_MAP["high"] == 0.8
    assert SEVERITY_WEIGHT_MAP["medium"] == 0.6
    assert SEVERITY_WEIGHT_MAP["low"] == 0.4
    assert SEVERITY_WEIGHT_MAP["very_low"] == 0.2
    assert SEVERITY_WEIGHT_MAP["none"] == 0.0


def test_classify_misconception_mocked_off_by_one():
    """Verify diagnostic parsing for an off-by-one boundary error."""
    mock_llm_response = MagicMock()
    mock_llm_response.content = '{"misconception_id": "ARR-03", "severity": "high", "rationale": "Learner sets upper bound to len(arr) causing index error."}'

    with patch("dsa_visualizer.tutor.get_structured_classifier_llm") as mock_get_llm:
        mock_instance = MagicMock()
        mock_instance.invoke.return_value = mock_llm_response
        mock_get_llm.return_value = mock_instance

        res = classify_misconception_structured(
            problem="Binary Search",
            user_prompt="Why is high initialized to len(arr) instead of len(arr) - 1?",
            code_line="high = len(arr)",
            variables={"low": 0, "high": 5},
            full_code="def binary_search(arr, target):\n    high = len(arr)",
        )

        assert res["misconception_id"] == "ARR-03"
        assert res["severity"] == "high"
        assert res["severity_weight"] == 0.8
        assert "off-by-one" in res["rationale"].lower() or "index" in res["rationale"].lower()


def test_classify_misconception_mocked_sound_question():
    """Verify clean inquiry produces None misconception and none severity."""
    mock_llm_response = MagicMock()
    mock_llm_response.content = '{"misconception_id": "NONE", "severity": "none", "rationale": "The learner correctly understands hash table lookups are O(1)."}'

    with patch("dsa_visualizer.tutor.get_structured_classifier_llm") as mock_get_llm:
        mock_instance = MagicMock()
        mock_instance.invoke.return_value = mock_llm_response
        mock_get_llm.return_value = mock_instance

        res = classify_misconception_structured(
            problem="Two Sum",
            user_prompt="Using seen[diff] allows finding the pair in a single O(N) pass, right?",
            code_line="seen[num] = i",
            variables={"seen": {2: 0}, "num": 7},
            full_code="def two_sum(nums, target): ...",
        )

        assert res["misconception_id"] is None
        assert res["severity"] == "none"
        assert res["severity_weight"] == 0.0


def test_classify_misconception_offline_fallback():
    """Verify that when LLM fails or network is down, local taxonomy signature is used."""
    with patch("dsa_visualizer.tutor.get_structured_classifier_llm", side_effect=RuntimeError("Network down")):
        res = classify_misconception_structured(
            problem="Binary Search",
            user_prompt="What happens if pointers cross without bounds check?",
            code_line="while left <= right:",
        )

        assert res["misconception_id"] == "ARR-01"
        assert res["severity"] == "high"
        assert res["severity_weight"] == 0.8
        assert "signature" in res["rationale"].lower()


def test_classify_question_misconception_backward_compat():
    """Verify the backward-compatible string wrapper returns clean ID string or None."""
    with patch("dsa_visualizer.tutor.classify_misconception_structured") as mock_diag:
        mock_diag.return_value = {
            "misconception_id": "REC-01",
            "severity": "very_high",
            "severity_weight": 1.0,
            "rationale": "Missing base case causes recursion overflow."
        }

        tag = classify_question_misconception(
            problem="Recursion",
            user_prompt="Why does fact(n) keep calling itself without checking if n <= 1?"
        )
        assert tag == "REC-01"


def test_server_ask_endpoint_integration_with_severity(test_db_path):
    """Test full /chat/ask FastAPI endpoint returns structured diagnostic and logs severity."""
    client = TestClient(app)

    payload = {
        "problem": "Binary Search",
        "user_prompt": "Why can't I access nums[len(nums)] in the loop?",
        "step_index": 2,
        "code_line": "high = len(nums)",
        "variables": {"low": 0, "high": 4},
        "learner_id": "test_learner_opt_a",
        "concept": "arrays_two_pointer",
        "db_path": test_db_path
    }

    # Mock tutor answer and structured classifier for deterministic test execution
    with patch("server.generate_tutor_answer", return_value="In Python, lists are 0-indexed so len is out of bounds."), \
         patch("server.classify_misconception_structured") as mock_classifier:

        mock_classifier.return_value = {
            "misconception_id": "ARR-03",
            "severity": "high",
            "severity_weight": 0.8,
            "rationale": "Attempting to access 1-past-the-end index."
        }

        response = client.post("/chat/ask", json=payload)
        assert response.status_code == 200
        data = response.json()

        assert data["misconception_id"] == "ARR-03"
        assert data["severity"] == "high"
        assert data["severity_weight"] == 0.8
        assert data["rationale"] == "Attempting to access 1-past-the-end index."
        assert "clm_state" in data
        assert data["clm_state"] is not None

        # Verify database record includes severity and severity_weight
        recent_events = get_recent_evidence("test_learner_opt_a", "arrays_two_pointer", db_path=test_db_path)
        assert len(recent_events) >= 1
        chat_ev = recent_events[0]
        assert chat_ev["misconception_id"] == "ARR-03"
        assert chat_ev["payload"]["severity"] == "high"
        assert chat_ev["payload"]["severity_weight"] == 0.8
