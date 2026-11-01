"""Unit tests for FastAPI local server server.py endpoints."""

from fastapi.testclient import TestClient
import pytest
import sqlite3

from clm_store import init_db
from server import app

client = TestClient(app)


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Fixture providing an isolated database path set via COGNIDSA_DB_PATH env var."""
    db_file = str(tmp_path / "test_server_phase8.db")
    init_db(db_file)
    monkeypatch.setenv("COGNIDSA_DB_PATH", db_file)
    return db_file


def test_health_check(temp_db):
    """Test GET /health returns 200 OK and status ok with active db_path."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["db_path"] == temp_db


def test_create_and_list_learners(temp_db):
    """Test POST /learners creates a new learner and GET /learners lists it."""
    # Initially empty
    res_list1 = client.get("/learners")
    assert res_list1.status_code == 200
    assert res_list1.json()["learners"] == []

    # Create learner_alpha
    res_create = client.post("/learners", json={"learner_id": "learner_alpha"})
    assert res_create.status_code == 200
    assert res_create.json()["status"] == "created"

    # List should now include learner_alpha
    res_list2 = client.get("/learners")
    assert res_list2.status_code == 200
    assert "learner_alpha" in res_list2.json()["learners"]


def test_get_learner_concepts(temp_db):
    """Test GET /learners/{learner_id}/concepts returns concept list."""
    client.post("/learners", json={"learner_id": "learner_beta"})

    res_concepts = client.get("/learners/learner_beta/concepts")
    assert res_concepts.status_code == 200
    data = res_concepts.json()
    assert data["learner_id"] == "learner_beta"
    assert len(data["concepts"]) >= 1
    assert data["concepts"][0]["concept"] == "recursion"


def test_log_chat_evidence_endpoint(temp_db):
    """Test POST /evidence/chat endpoint logs chat confusion event."""
    payload = {
        "learner_id": "learner_chat_01",
        "concept": "recursion",
        "message_id": "m101",
        "user_prompt": "Why does recursion blow the stack?",
        "confusion_category": "conceptual_gap",
        "misconception_id": "REC-01",
        "sentiment_score": -0.8,
        "is_resolved": False,
        "step_index": 2
    }
    response = client.post("/evidence/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "logged"
    assert "event_id" in data
    assert data["event_id"] > 0


def test_log_hesitation_evidence_endpoint(temp_db):
    """Test POST /evidence/hesitation endpoint logs visualization hesitation event."""
    payload = {
        "learner_id": "learner_hes_01",
        "concept": "sorting",
        "event_type": "pause",
        "step_index": 4,
        "dwell_time_ms": 4500,
        "misconception_id": "SORT-01",
        "interaction_sequence": ["step", "pause"]
    }
    response = client.post("/evidence/hesitation", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "logged"
    assert "event_id" in data
    assert data["event_id"] > 0


def test_create_session_endpoint(temp_db, monkeypatch):
    """Test POST /session invokes orchestrator.run_session and returns JSON."""
    captured_kwargs = {}

    def mock_run_session(learner_id=None, concept=None, problem="", db_path=None):
        captured_kwargs["learner_id"] = learner_id
        captured_kwargs["concept"] = concept
        captured_kwargs["problem"] = problem
        captured_kwargs["db_path"] = db_path
        return {
            "output_path": "output/visualization-mock.html",
            "code": "print('hello')",
            "trace": {"steps": []},
            "adaptation_context": {"severity": "low"}
        }

    monkeypatch.setattr("server.run_session", mock_run_session)

    payload = {
        "learner_id": "test_learner",
        "concept": "recursion",
        "problem": "Write factorial"
    }
    response = client.post("/session", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["output_path"] == "output/visualization-mock.html"
    assert data["adaptation_context"]["severity"] == "low"
    assert captured_kwargs["learner_id"] == "test_learner"
    assert captured_kwargs["db_path"] == temp_db


def test_create_session_empty_problem():
    """Test POST /session with empty problem returns 400 Bad Request."""
    payload = {"problem": "   "}
    response = client.post("/session", json=payload)
    assert response.status_code == 400
    assert "cannot be empty" in response.json()["detail"]


def test_ask_tutor_endpoint(monkeypatch):
    """Test POST /chat/ask invokes generate_tutor_answer and returns reply."""
    captured = {}

    def mock_generate_tutor_answer(**kwargs):
        captured.update(kwargs)
        return "The parameters nums and target are the search array and required sum."

    monkeypatch.setattr("server.generate_tutor_answer", mock_generate_tutor_answer)

    payload = {
        "problem": "Two Sum",
        "user_prompt": "why parameters nums, target are passed",
        "step_index": 0,
        "code_line": "def two_sum(nums, target):",
        "variables": {},
        "explanation": "Function entry",
        "full_code": "def two_sum(nums, target):\n    pass"
    }

    response = client.post("/chat/ask", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "reply" in data
    assert "nums and target" in data["reply"]
    assert captured["problem"] == "Two Sum"
    assert captured["step_index"] == 0


def test_ask_tutor_with_misconception_and_clm_update(temp_db, monkeypatch):
    """Test POST /chat/ask classifies misconception, logs evidence, and immediately updates CLM."""
    def mock_generate_tutor_answer(**kwargs):
        return "In two pointers, you compare arr[left] with target, not left directly."

    def mock_classify_question_misconception(**kwargs):
        return "ARR-02"

    monkeypatch.setattr("server.generate_tutor_answer", mock_generate_tutor_answer)
    monkeypatch.setattr("server.classify_question_misconception", mock_classify_question_misconception)

    payload = {
        "learner_id": "learner_live_01",
        "concept": "arrays_two_pointer",
        "problem": "Two Sum II",
        "user_prompt": "why is left compared with target instead of arr[left]?",
        "step_index": 3,
        "code_line": "if left == target:",
        "variables": {"left": 0, "target": 9}
    }

    response = client.post("/chat/ask", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["misconception_id"] == "ARR-02"
    assert data["clm_state"] is not None
    assert "ARR-02" in data["clm_state"]["misconceptions"]
    assert data["clm_state"]["mastery"] < 0.50

    # Verify SQLite database persistence directly
    with sqlite3.connect(temp_db) as conn:
        c = conn.cursor()
        # Check evidence row
        c.execute("SELECT learner_id, concept, evidence_type, misconception_id FROM evidence_events WHERE learner_id = 'learner_live_01'")
        ev_row = c.fetchone()
        assert ev_row is not None
        assert ev_row[0] == "learner_live_01"
        assert ev_row[1] == "arrays_two_pointer"
        assert ev_row[2] == "chat_confusion"
        assert ev_row[3] == "ARR-02"

        # Check CLM state row
        c.execute("SELECT mastery, misconceptions, severity FROM clm_state WHERE learner_id = 'learner_live_01' AND concept = 'arrays_two_pointer'")
        clm_row = c.fetchone()
        assert clm_row is not None
        assert "ARR-02" in clm_row[1]


def test_ask_tutor_neutral_question(temp_db, monkeypatch):
    """Test POST /chat/ask returns None misconception_id for neutral/clarifying question."""
    def mock_generate_tutor_answer(**kwargs):
        return "This step initializes the left pointer to 0."

    def mock_classify_question_misconception(**kwargs):
        return None

    monkeypatch.setattr("server.generate_tutor_answer", mock_generate_tutor_answer)
    monkeypatch.setattr("server.classify_question_misconception", mock_classify_question_misconception)

    payload = {
        "learner_id": "learner_neutral_01",
        "concept": "arrays_two_pointer",
        "problem": "Two Sum",
        "user_prompt": "What does this line do?",
        "step_index": 0,
        "code_line": "left = 0",
        "variables": {"left": 0}
    }

    response = client.post("/chat/ask", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["misconception_id"] is None
    assert data["clm_state"] is not None


def test_tutor_response_safeguard_against_metadata_regression():
    """Deliverable 3: Ensure user-facing response is natural language and not safety/classifier metadata."""
    from dsa_visualizer.tutor import is_invalid_tutor_reply, generate_tutor_answer

    # 1. Direct validation of safety string detector
    assert is_invalid_tutor_reply("User Safety: safe") is True
    assert is_invalid_tutor_reply("safe") is True
    assert is_invalid_tutor_reply("unsafe") is True
    assert is_invalid_tutor_reply("ARR-02") is True
    assert is_invalid_tutor_reply("REC-01") is True
    assert is_invalid_tutor_reply("NONE") is True
    assert is_invalid_tutor_reply("") is True

    valid_answer = "The parameter nums is passed to provide the input list of numbers to be modified in-place."
    assert is_invalid_tutor_reply(valid_answer) is False

    # 2. Test actual answer generation for the regression query
    payload = {
        "problem": "Remove Duplicates from Sorted Array",
        "user_prompt": "why parameter 'nums' is passed in removeDuplicates?",
        "step_index": 0,
        "code_line": "def removeDuplicates(nums):",
        "variables": {"nums": [1, 1, 2]},
        "explanation": "Function entry for removeDuplicates",
        "full_code": "def removeDuplicates(nums):\n    if not nums: return 0\n    i = 0\n    for j in range(1, len(nums)):\n        if nums[j] != nums[i]:\n            i += 1\n            nums[i] = nums[j]\n    return i + 1"
    }

    response = client.post("/chat/ask", json=payload)
    assert response.status_code == 200
    data = response.json()

    reply = data.get("reply", "")
    assert reply, "Tutor reply must not be empty"
    assert "User Safety:" not in reply, "Tutor reply must not contain safety metadata"
    assert reply.strip().lower() not in ["safe", "unsafe", "none", "arr-02", "rec-01"], "Tutor reply must be an explanation"
    assert len(reply) > 20, "Tutor reply must be a full explanatory sentence"
    assert any(term in reply.lower() for term in ["num", "array", "param", "input", "element", "duplicate"]), "Tutor reply must explain the question context"
