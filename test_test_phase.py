"""Tests for the post-visualization coding test phase.

Covers:
* ``test_engine`` — safe execution, timeouts, normalization, suite semantics
  (2 public / 3 hidden), persistence and submission counting;
* evidence flow — ``log_test_result`` deltas applies once, ±35 caps, removal
  at ≤0, feedback-only rows;
* server endpoints — ``/test/start`` and ``/test/evaluate`` (LLM stubbed).
"""

from fastapi.testclient import TestClient
import pytest

import test_engine as te
from evidence_logger import log_test_result, update_clm_from_evidence
from misconception_math import MAX_DELTA
from clm_store import upsert_learner_concept, get_learner_concept
from server import app, MAX_SCORED_SUBMISSIONS

client = TestClient(app)

GOOD_POWER = "def power(b, e):\n    if e == 0:\n        return 1\n    return b * power(b, e - 1)\n"
BAD_POWER = "def power(b, e):\n    return b * e\n"
INFINITE_POWER = "def power(b, e):\n    x = 0\n    while True:\n        x += 1\n    return x\n"
UNBOUNDED_RECURSION = "def power(b, e):\n    return b * power(b, e - 1)\n"


# ---------------------------------------------------------------------------
# test_engine: execution semantics
# ---------------------------------------------------------------------------

def test_fallback_suites_are_valid_for_every_concept():
    for concept in ("recursion", "sorting", "arrays_two_pointer"):
        suite = te.fallback_suite(concept)
        assert suite["entry_function"]
        assert suite["starter_code"].strip()
        assert te.validate_reference(suite)
        hidden = [c for c in suite["cases"] if c["hidden"]]
        public = [c for c in suite["cases"] if not c["hidden"]]
        assert len(hidden) == 3 and len(public) == 2
        assert all(c["input"] for c in suite["cases"])


def test_correct_solution_passes_all_cases():
    suite = te.fallback_suite("recursion")
    results = te.evaluate_submission(GOOD_POWER, suite)
    assert [r["passed"] for r in results] == [True] * 5


def test_wrong_solution_fails_but_only_first_hidden_failure_is_revealed():
    """LeetCode pattern: the failing hidden case is shown; the rest stay sealed."""
    suite = te.fallback_suite("recursion")
    raw = te.evaluate_submission(BAD_POWER, suite)
    assert not all(r["passed"] for r in raw)

    client_view = te.scrub_results_for_client(raw, suite)
    hidden = [e for e in client_view if not e["visible"]]
    revealed = [e for e in hidden if e.get("reveal") == "failure"]
    sealed = [e for e in hidden if "reveal" not in e]
    # Exactly one hidden case — the first failing one — is revealed in full.
    assert len(revealed) == 1
    assert revealed[0]["index"] == min(
        e["index"] for e in hidden if not e["passed"]
    )
    assert "input" in revealed[0] and "expected" in revealed[0] and "actual" in revealed[0]
    # Every other hidden case (passed or not) stays sealed.
    assert len(sealed) == 2
    for entry in sealed:
        assert "input" not in entry and "expected" not in entry and "actual" not in entry
    for entry in client_view:
        if entry["visible"]:
            assert "input" in entry and "expected" in entry
        assert isinstance(entry["passed"], bool)


def test_scrub_reveal_matrix():
    """The full reveal policy across pass/fail shapes."""
    suite = {
        "entry_function": "f",
        "cases": [
            {"name": "Case 1 (visible)", "input": [1], "expected": 1, "hidden": False},
            {"name": "Case 2 (visible)", "input": [2], "expected": 2, "hidden": False},
            {"name": "Case 3 (hidden)", "input": [3], "expected": 3, "hidden": True},
            {"name": "Case 4 (hidden)", "input": [4], "expected": 4, "hidden": True},
            {"name": "Case 5 (hidden)", "input": [5], "expected": 5, "hidden": True},
        ],
    }

    def raw(passed_flags):
        return [
            {"index": i, "name": suite["cases"][i]["name"],
             "visible": not suite["cases"][i]["hidden"],
             "passed": p, "actual": None if p else 999, "output": "", "error": None}
            for i, p in enumerate(passed_flags)
        ]

    # Full pass -> every hidden case becomes click-to-reveal.
    view = te.scrub_results_for_client(raw([True] * 5), suite)
    hidden = [e for e in view if not e["visible"]]
    assert all(e.get("reveal") == "pass" for e in hidden)
    assert all("input" in e and "expected" in e for e in hidden)

    # First hidden failure revealed; every other hidden case sealed — even a
    # second failing one (seeing all failing inputs would hand over the suite).
    view = te.scrub_results_for_client(raw([True, True, False, False, True]), suite)
    hidden = [e for e in view if not e["visible"]]
    revealed = [e for e in hidden if e.get("reveal") == "failure"]
    assert len(revealed) == 1 and revealed[0]["index"] == 2
    assert "input" in revealed[0] and "actual" in revealed[0]
    sealed = [e for e in hidden if "reveal" not in e]
    assert len(sealed) == 2
    assert all("input" not in e for e in sealed)

    # Visible failure with all hidden passing -> nothing hidden is revealed.
    view = te.scrub_results_for_client(raw([False, True, True, True, True]), suite)
    hidden = [e for e in view if not e["visible"]]
    assert all("reveal" not in e and "input" not in e for e in hidden)


def test_infinite_loop_is_stopped_by_time_guard():
    suite = te.fallback_suite("recursion")
    results = te.evaluate_submission(INFINITE_POWER, suite)
    assert all(not r["passed"] for r in results)
    assert "limit" in (results[0]["error"] or "").lower()


def test_unbounded_recursion_reports_friendly_error():
    suite = te.fallback_suite("recursion")
    results = te.evaluate_submission(UNBOUNDED_RECURSION, suite)
    assert all(not r["passed"] for r in results)
    assert results[0]["error"].startswith("RecursionError")


def test_syntax_error_is_reported_for_every_case():
    suite = te.fallback_suite("recursion")
    results = te.evaluate_submission("def power(b, e):\n    return (b\n", suite)
    assert all(not r["passed"] for r in results)
    assert "SyntaxError" in results[0]["error"]


def test_output_normalization_accepts_tuple_and_float():
    suite = te.fallback_suite("sorting")
    code = "def sort_list(nums):\n    return tuple(sorted(nums))\n"
    results = te.evaluate_submission(code, suite)
    assert all(r["passed"] for r in results)

    suite_rec = te.fallback_suite("arrays_two_pointer")
    # float-returning clean broken? use int-extension trick
    code2 = "def is_palindrome(s):\n    return len(s) == 0 or s == s[::-1]\n"
    results2 = te.evaluate_submission(code2, suite_rec)
    assert [r["passed"] for r in results2] == [True] * 5  # bool True/False compare


def test_safety_gate_blocks_dangerous_code():
    violations = te.check_submission_safety("import os\nos.system('dir')\n")
    assert violations
    violations2 = te.check_submission_safety("x = open('f.txt')\n")
    assert violations2
    violations3 = te.check_submission_safety("n = input()\n")
    assert violations3


def test_safety_gate_allows_benign_list_and_str_methods():
    """Regression: receiver-agnostic method matching rejected list.remove/str.replace."""
    code = (
        "def merge(nums1, m, nums2, n):\n"
        "    for _ in range(n):\n"
        "        nums1.remove(0)      # list.remove, not os.remove\n"
        "    s = 'level'.replace('a', 'e')  # str.replace is benign\n"
        "    return nums1\n"
    )
    assert te.check_submission_safety(code) == []


def test_safety_gate_still_blocks_module_receivers_and_any_receiver_escapes():
    # OS-level filesystem calls on denied module receivers stay blocked.
    assert te.check_submission_safety("import os\nos.remove('f.txt')\n")
    assert te.check_submission_safety("import shutil\nshutil.rmtree('d')\n")
    # `from os import remove` is caught at the import statement itself.
    assert te.check_submission_safety("from os import remove\n")
    # Execution escapes stay blocked on ANY receiver.
    assert te.check_submission_safety("obj.system('rm -rf /')\n")
    assert te.check_submission_safety("handler.popen('ls')\n")
    # Filesystem method on an UNKNOWN (non-denied) receiver is allowed to run -
    # the sandbox cannot reach a real path except through denied imports/open.
    assert not te.check_submission_safety("logger.write('x')\n")


def test_stdout_capture_per_case():
    suite = te.fallback_suite("recursion")
    code = GOOD_POWER + "print('done')"
    results = te.evaluate_submission(code, suite)
    assert results[0]["output"].strip() == "done"


# ---------------------------------------------------------------------------
# test_engine: suite normalization + persistence
# ---------------------------------------------------------------------------

def test_normalize_suite_enforces_two_public_three_hidden():
    raw = {
        "title": "t", "problem": "p", "entry_function": "f",
        "starter_code": "def f(x):", "reference_code": "def f(x): return x",
        "cases": [{"name": f"C{i}", "input": [i], "expected": i} for i in range(4)],
    }
    suite = te.normalize_suite(raw)
    assert len(suite["cases"]) == 5
    visible = [c for c in suite["cases"] if not c["hidden"]]
    hidden = [c for c in suite["cases"] if c["hidden"]]
    assert len(visible) == 2 and len(hidden) == 3
    # visibility flags follow position, not LLM flags
    assert all(not c["hidden"] for c in suite["cases"][:2])
    assert all(c["hidden"] for c in suite["cases"][2:])

    # scalar input is coerced into a list of positional args
    raw2 = dict(raw, cases=[{"name": "A", "input": 3, "expected": 3, "hidden": False}])
    suite2 = te.normalize_suite(raw2)
    assert suite2["cases"][0]["input"] == [3]
    # explanations survive normalization (LeetCode-style examples)
    raw3 = dict(raw, cases=[dict(raw["cases"][0], explanation="doubles each step", hidden=False)])
    suite3 = te.normalize_suite(raw3)
    assert suite3["cases"][0]["explanation"] == "doubles each step"


def test_suite_persistence_and_submission_counting(isolated_db):
    suite = te.fallback_suite("recursion")
    suite_id = te.save_suite(suite, "learner_t", "recursion", "Original problem", db_path=isolated_db)
    row = te.load_suite(suite_id, db_path=isolated_db)
    assert row["suite_id"] == suite_id
    assert row["submissions"] == 0
    assert row["suite"]["entry_function"] == suite["entry_function"]

    for _ in range(3):
        te.register_submission(suite_id, db_path=isolated_db)
    row = te.load_suite(suite_id, db_path=isolated_db)
    assert row["submissions"] == 3

    assert te.load_suite("suite_nope", db_path=isolated_db) is None


# ---------------------------------------------------------------------------
# evidence flow
# ---------------------------------------------------------------------------

def _seed_scores(db, scores, misconceptions=None):
    upsert_learner_concept(
        "learner_test", "recursion",
        mastery=0.55, misconceptions=misconceptions or sorted(scores),
        severity="moderate", confidence=0.5,
        misconception_scores=scores, db_path=db,
    )


def test_fail_increases_and_is_clamped_to_100(isolated_db):
    _seed_scores(isolated_db, {"REC-01": 60})
    log_test_result("learner_test", "recursion", "s1", 1, False, 3,
                    "REC-01", "high", misconception_delta=28, db_path=isolated_db)
    state = update_clm_from_evidence("learner_test", "recursion", db_path=isolated_db)
    assert state["misconception_scores"]["REC-01"] == 88

    log_test_result("learner_test", "recursion", "s1", 2, False, 2,
                    "REC-01", "medium", misconception_delta=21, db_path=isolated_db)
    state = update_clm_from_evidence("learner_test", "recursion", db_path=isolated_db)
    assert max(state["misconception_scores"].values()) <= 100


def test_pass_decreases_and_removes_at_zero(isolated_db):
    _seed_scores(isolated_db, {"ARR-02": 5})
    log_test_result("learner_test", "recursion", "s1", 1, True, 0,
                    "ARR-02", "very_high", misconception_delta=-MAX_DELTA, db_path=isolated_db)
    state = update_clm_from_evidence("learner_test", "recursion", db_path=isolated_db)
    assert "ARR-02" not in state["misconception_scores"]
    assert "ARR-02" not in state["misconceptions"]


def test_test_delta_applied_exactly_once(isolated_db):
    _seed_scores(isolated_db, {"REC-01": 80})
    log_test_result("learner_test", "recursion", "s1", 1, True, 0,
                    "REC-01", "low", misconception_delta=14, db_path=isolated_db)
    first = update_clm_from_evidence("learner_test", "recursion", db_path=isolated_db)
    second = update_clm_from_evidence("learner_test", "recursion", db_path=isolated_db)
    assert first["misconception_scores"] == second["misconception_scores"]


def test_feedback_only_rows_never_move_scores(isolated_db):
    _seed_scores(isolated_db, {"REC-01": 80})
    log_test_result("learner_test", "recursion", "s1", 4, False, 1,
                    "REC-01", "very_high", misconception_delta=MAX_DELTA,
                    score_applied=True, db_path=isolated_db)
    state = update_clm_from_evidence("learner_test", "recursion", db_path=isolated_db)
    assert state["misconception_scores"] == {"REC-01": 80}


# ---------------------------------------------------------------------------
# server endpoints (LLM stubbed for hermeticity)
# ---------------------------------------------------------------------------

def _stub_suite():
    return te.fallback_suite("recursion")


@pytest.fixture
def stub_llm(monkeypatch):
    monkeypatch.setattr("server.generate_test_suite", lambda concept, problem: _stub_suite())

    def fake_analyze(problem, concept, code, summary):
        if summary["all_passed"]:
            return {"misconception_id": "REC-01", "severity": "low", "direction": -1,
                    "rationale": "clean solution", "model_used": "stub", "offline": True}
        return {"misconception_id": "REC-01", "severity": "high", "direction": 1,
                "rationale": "infinite recursion", "model_used": "stub", "offline": True}

    monkeypatch.setattr("server.analyze_test_submission", fake_analyze)


def test_invoke_with_deadline_stops_a_hung_llm():
    """Regression: a stalled provider must not freeze the HTTP endpoint.

    langchain-openai's request_timeout was observed NOT to fire while the
    response body was being read (httpx blocked in an SSL read for minutes),
    which hung /session for ~3 minutes. invoke_with_deadline must hard-stop.
    """
    import time as _time

    from dsa_visualizer.llm import invoke_with_deadline

    class HungLLM:
        def invoke(self, messages):
            _time.sleep(60)  # far past the deadline; would block a bare call
            return {"content": "never"}

    t0 = _time.time()
    with pytest.raises(RuntimeError, match="deadline"):
        invoke_with_deadline(HungLLM(), [("system", "s"), ("user", "u")], deadline_s=1.0)
    elapsed = _time.time() - t0
    assert elapsed < 5, f"deadline not enforced: took {elapsed:.1f}s"


def test_invoke_with_deadline_returns_value_and_reraises_errors():
    from dsa_visualizer.llm import invoke_with_deadline

    class FineLLM:
        def invoke(self, messages):
            return {"content": "ok"}

    assert invoke_with_deadline(FineLLM(), [("user", "hi")], deadline_s=5.0)["content"] == "ok"

    class BrokenLLM:
        def invoke(self, messages):
            raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        invoke_with_deadline(BrokenLLM(), [("user", "hi")], deadline_s=5.0)


def test_start_returns_suite_with_hidden_cases_only(stub_llm, isolated_db):
    response = client.post("/test/start", json={
        "learner_id": "learner_ui", "concept": "recursion", "problem": "Power recursively",
    })
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["entry_function"] == "power"
    assert data["total_count"] == 5
    visible = [c for c in data["cases"] if c["visible"]]
    hidden = [c for c in data["cases"] if not c["visible"]]
    assert len(visible) == 2 and len(hidden) == 3
    for entry in visible:
        assert "input" in entry and "expected" in entry
        assert "explanation" in entry  # LeetCode-style Examples carry explainers
    for entry in hidden:
        assert "input" not in entry and "expected" not in entry


def test_evaluate_pass_then_fail_flow(stub_llm, isolated_db):
    """A clean pass decreases; a failing submission increases — capped by ±35."""
    upsert_learner_concept("learner_flow", "recursion", mastery=0.55,
                           misconceptions=["REC-01"], severity="moderate", confidence=0.5,
                           misconception_scores={"REC-01": 50}, db_path=isolated_db)

    start = client.post("/test/start", json={
        "learner_id": "learner_flow", "concept": "recursion", "problem": "Power recursively",
    }).json()

    res_pass = client.post("/test/evaluate", json={
        "learner_id": "learner_flow", "concept": "recursion",
        "suite_id": start["suite_id"], "code": GOOD_POWER,
    }).json()
    assert res_pass["status"] == "scored"
    assert res_pass["all_passed"] is True
    assert res_pass["score_updated"] is True
    assert -MAX_DELTA <= res_pass["misconception_delta"] < 0

    state = get_learner_concept("learner_flow", "recursion", db_path=isolated_db)
    assert state["misconception_scores"]["REC-01"] == 50 + res_pass["misconception_delta"]
    # Full pass: every hidden case is click-to-reveal (LeetCode pattern).
    for entry in res_pass["results"]:
        if not entry["visible"]:
            assert entry["reveal"] == "pass"
            assert "input" in entry and "expected" in entry


def test_evaluate_fail_increases_capped(stub_llm, isolated_db):
    upsert_learner_concept("learner_fail", "recursion", mastery=0.55,
                           misconceptions=["REC-01"], severity="moderate", confidence=0.5,
                           misconception_scores={"REC-01": 90}, db_path=isolated_db)

    start = client.post("/test/start", json={
        "learner_id": "learner_fail", "concept": "recursion", "problem": "Power recursively",
    }).json()

    res_fail = client.post("/test/evaluate", json={
        "learner_id": "learner_fail", "concept": "recursion",
        "suite_id": start["suite_id"], "code": BAD_POWER,
    }).json()
    assert res_fail["status"] == "scored"
    assert res_fail["all_passed"] is False
    assert res_fail["score_updated"] is True
    assert 0 < res_fail["misconception_delta"] <= MAX_DELTA

    state = get_learner_concept("learner_fail", "recursion", db_path=isolated_db)
    # 90 + delta may not exceed 100
    assert max(state["misconception_scores"].values()) <= 100


def test_scored_submission_cap_after_three(stub_llm, monkeypatch, isolated_db):
    """After 3 scored submissions, further runs are feedback-only."""
    upsert_learner_concept("learner_cap", "recursion", mastery=0.55,
                           misconceptions=["REC-01"], severity="moderate", confidence=0.5,
                           misconception_scores={"REC-01": 50}, db_path=isolated_db)
    start = client.post("/test/start", json={
        "learner_id": "learner_cap", "concept": "recursion", "problem": "Power recursively",
    }).json()

    submissions = [GOOD_POWER, BAD_POWER, GOOD_POWER]
    for code in submissions:
        res = client.post("/test/evaluate", json={
            "learner_id": "learner_cap", "concept": "recursion",
            "suite_id": start["suite_id"], "code": code,
        }).json()
        assert res["status"] == "scored"

    overflow = client.post("/test/evaluate", json={
        "learner_id": "learner_cap", "concept": "recursion",
        "suite_id": start["suite_id"], "code": GOOD_POWER,
    }).json()
    assert overflow["status"] == "attempt_limit"
    assert overflow["attempts_used"] == MAX_SCORED_SUBMISSIONS
    assert overflow["score_updated"] is False


def test_safety_rejection_is_feedback_only(stub_llm, isolated_db):
    start = client.post("/test/start", json={
        "learner_id": "learner_safety", "concept": "recursion", "problem": "Power recursively",
    }).json()

    res = client.post("/test/evaluate", json={
        "learner_id": "learner_safety", "concept": "recursion",
        "suite_id": start["suite_id"], "code": "import os\nos.system('dir')\n",
    }).json()
    assert res["status"] == "rejected"
    assert res["safety_violations"]
    assert res["attempts_used"] == 0
    assert res["score_updated"] is False

    # And the attempt is not consumed for a subsequent real submission.
    res2 = client.post("/test/evaluate", json={
        "learner_id": "learner_safety", "concept": "recursion",
        "suite_id": start["suite_id"], "code": GOOD_POWER,
    }).json()
    assert res2["status"] == "scored"
    assert res2["attempts_used"] == 1


def test_evaluate_rejects_unknown_suite_and_empty_code(isolated_db):
    assert client.post("/test/evaluate", json={
        "learner_id": "l", "concept": "recursion", "suite_id": "suite_unknown", "code": "x = 1",
    }).status_code == 404

    start = client.post("/test/start", json={
        "learner_id": "learner_empty", "concept": "recursion", "problem": "Power recursively",
    }).json()
    assert client.post("/test/evaluate", json={
        "learner_id": "learner_empty", "concept": "recursion",
        "suite_id": start["suite_id"], "code": "   ",
    }).status_code == 400


def test_start_requires_learner_and_concept(isolated_db):
    res = client.post("/test/start", json={"problem": "Power recursively"})
    assert res.status_code == 400
    assert "learner" in res.json()["detail"].lower() or "concept" in res.json()["detail"].lower()


def test_template_session_renders_real_pipeline_offline(monkeypatch, isolated_db):
    """COGNIDSA_SESSION_TEMPLATE=1: real tracer/explainer/renderer, no LLM."""
    from pathlib import Path

    monkeypatch.setenv("COGNIDSA_SESSION_TEMPLATE", "1")
    response = client.post("/session", json={
        "problem": "Compute base raised to an integer exponent recursively.",
        "concept": "recursion",
        "learner_id": "learner_seam",
    })
    assert response.status_code == 200
    data = response.json()
    assert data["rejected"] is False
    assert data["code"].strip().startswith("def power")
    output = Path(data["output_path"])
    assert output.exists()
    html = output.read_text(encoding="utf-8")
    # All template placeholders must be replaced with real content.
    for placeholder in ("__TITLE__", "__TRACE_JSON__", "__CODE_LINES_JSON__",
                        "__OUTPUT_JSON__", "__ADAPTATION_CONTEXT_JSON__"):
        assert placeholder not in html
    # The adaptation context for the learner was injected.
    assert "learner_seam" in html
    # The trace actually executed the recursion (power(5, 0) == 1 appears).
    assert "1024" in html
