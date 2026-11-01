"""Unit tests for Orchestrator module orchestrator.py and graph integration."""

from pathlib import Path
import pytest
import sqlite3

from clm_store import init_db, upsert_learner_concept
from dsa_visualizer.nodes import render_node, WorkflowState
from orchestrator import run_session


@pytest.fixture
def temp_db(tmp_path):
    """Fixture providing an isolated SQLite database path with seeded CLM record."""
    db_file = str(tmp_path / "test_orchestrator_clm.db")
    init_db(db_file)
    upsert_learner_concept(
        learner_id="learner_orch_01",
        concept="recursion",
        mastery=0.30,
        misconceptions=["REC-01", "REC-02"],
        severity="high",
        confidence=0.40,
        db_path=db_file
    )
    return db_file


def test_run_session_with_learner_id(temp_db, monkeypatch, tmp_path):
    """Test run_session with a valid learner_id and concept attached."""
    captured_state = {}

    # Mock build_graph to intercept graph invocation state
    def mock_build_graph():
        class DummyGraph:
            def invoke(self, state):
                nonlocal captured_state
                captured_state = state
                return {
                    "output_path": str(tmp_path / "dummy_out.html"),
                    "trace": {"steps": []},
                    "code": "print('hello')"
                }
        return DummyGraph()

    monkeypatch.setattr("orchestrator.build_graph", mock_build_graph)

    res = run_session(
        learner_id="learner_orch_01",
        concept="recursion",
        problem="Write recursive fibonacci",
        db_path=temp_db
    )

    assert "adaptation_context" in captured_state
    ctx = captured_state["adaptation_context"]
    assert ctx["severity"] == "high"
    assert ctx["pacing_multiplier"] == 0.50
    assert ctx["explanation_depth"] == "extended"
    assert "call_stack_panel" in ctx["emphasis"]
    assert ctx["hint_style"] == "scaffolded"
    assert res["code"] == "print('hello')"


def test_run_session_without_learner_id(monkeypatch, tmp_path):
    """Test run_session with learner_id=None (no-op path for backward compatibility)."""
    captured_state = {}

    def mock_build_graph():
        class DummyGraph:
            def invoke(self, state):
                nonlocal captured_state
                captured_state = state
                return {
                    "output_path": str(tmp_path / "dummy_out.html"),
                    "trace": {"steps": []},
                    "code": "print('unmodified')"
                }
        return DummyGraph()

    monkeypatch.setattr("orchestrator.build_graph", mock_build_graph)

    res = run_session(
        learner_id=None,
        concept=None,
        problem="Binary search algorithm"
    )

    assert "adaptation_context" not in captured_state
    assert captured_state["problem"] == "Binary search algorithm"
    assert res["code"] == "print('unmodified')"


def test_render_node_missing_adaptation_context(tmp_path, monkeypatch):
    """Confirm render_node handles missing adaptation_context safely without error."""
    # Prevent actual browser pop-up during automated tests
    monkeypatch.setattr("webbrowser.open", lambda uri: None)

    sample_html = "<html><body>__ADAPTATION_CONTEXT_JSON__</body></html>"
    state: WorkflowState = {
        "problem": "Simple test",
        "rejected": False,
        "rejection_reason": "",
        "code": "print(1)",
        "trace": {"steps": []},
        "html": sample_html,
        "output_path": ""
    }

    # Calling render_node on state missing adaptation_context key
    result = render_node(state)
    assert "output_path" in result

    output_file = Path(result["output_path"])
    assert output_file.exists()
    content = output_file.read_text(encoding="utf-8")
    assert "null" in content
    assert "__ADAPTATION_CONTEXT_JSON__" not in content


def test_render_node_byte_for_byte_backward_compatibility(tmp_path, monkeypatch):
    """Assert byte-for-byte exact equality between rendering with learner_id=None vs pre-Phase-4 template substitution."""
    monkeypatch.setattr("webbrowser.open", lambda uri: None)

    raw_template = "<html><head><script>const ADAPTATION_CONTEXT = __ADAPTATION_CONTEXT_JSON__;</script></head><body>Unmodified</body></html>"
    expected_unmodified_html = raw_template.replace("__ADAPTATION_CONTEXT_JSON__", "null")

    state_without_ctx: WorkflowState = {
        "problem": "Unmodified run",
        "html": raw_template
    }

    result = render_node(state_without_ctx)
    rendered_file = Path(result["output_path"])
    actual_rendered_html = rendered_file.read_text(encoding="utf-8")

    # Assert byte-for-byte string equality
    assert actual_rendered_html == expected_unmodified_html

