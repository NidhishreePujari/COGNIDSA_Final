"""Regression tests for misconception detection/CLM improvements.

These lock in the fixes:
  * offline signature matcher covers SORT-05 pivot, premature termination, etc.
  * severity floor lifts under-rated misconceptions toward taxonomy defaults.
  * /chat/ask no longer 500s when the LLM rationale contains non-ASCII text.
"""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from dsa_visualizer.tutor import match_taxonomy_signatures, classify_misconception_structured
from clm_store import init_db
from evidence_logger import init_evidence_db
from server import app


def test_offline_signature_pivot_stale():
    assert match_taxonomy_signatures("pivot index gets stale after swap") == "SORT-05"


def test_offline_signature_premature_termination():
    assert match_taxonomy_signatures("is the array already sorted after first pass?") == "SORT-03"


def test_offline_signature_accumulator_dropped():
    assert match_taxonomy_signatures("base case returns 0 instead of acc, accumulator dropped") == "REC-05"


def test_severity_floor_lifts_underrated():
    mock_resp = MagicMock()
    mock_resp.content = '{"misconception_id": "ARR-03", "severity": "low", "rationale": "off by one"}'
    with patch("dsa_visualizer.tutor.get_structured_classifier_llm") as m:
        inst = MagicMock()
        inst.invoke.return_value = mock_resp
        m.return_value = inst
        res = classify_misconception_structured("Binary Search", "nums[len(nums)]?", code_line="high=len(nums)")
    assert res["misconception_id"] == "ARR-03"
    # taxonomy rates ARR-03 as high (0.8); floor lifts low (0.4) -> high
    assert res["severity"] == "high"
    assert res["severity_weight"] == 0.8


def test_chat_ask_no_500_on_nonascii_rationale():
    db = tempfile.mktemp(suffix=".db")
    init_db(db)
    init_evidence_db(db)
    client = TestClient(app)
    nonascii = "The learner confuses bounds \u2013 an off-by-one misunderstanding."
    with patch("server.generate_tutor_answer", return_value="ok"), \
         patch("server.classify_misconception_structured") as mc:
        mc.return_value = {
            "misconception_id": "ARR-03",
            "severity": "high",
            "severity_weight": 0.8,
            "misconception_delta": 28,
            "rationale": nonascii,
        }
        payload = {
            "problem": "Binary Search",
            "user_prompt": "Why nums[len(nums)]?",
            "step_index": 1,
            "code_line": "high = len(nums)",
            "learner_id": "t",
            "concept": "arrays_two_pointer",
            "db_path": db,
        }
        resp = client.post("/chat/ask", json=payload)
        assert resp.status_code == 200, resp.text
        assert resp.json()["misconception_id"] == "ARR-03"
