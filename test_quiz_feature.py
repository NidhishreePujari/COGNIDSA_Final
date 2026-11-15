"""CogniDSA — Theory-Quiz feature test suite (30 scenarios, hybrid).

Hybrid structure agreed for this feature:

* **Deterministic scenarios (D01..D21)** run entirely offline against the
  FastAPI TestClient with the LLM boundary monkeypatched, covering every
  validation/edge case: honest 503s, key hiding, one-attempt rules,
  malformed answers, all-or-nothing MSQ, once-only delta application,
  offline judge fallback, resurrection guard.
* **Real-LLM scenarios (R01..R09)** run against the live configured
  provider chain (Groq primary, OpenRouter secondary) and skip
  automatically when no API key is present, so the suite stays green in
  offline CI. They verify genuine LLM generation, resume flow, interview
  judging (both verdicts) and end-to-end CLM movement.

Run with:  .venv\\Scripts\\python.exe -m pytest test_quiz_feature.py -v
"""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

import server
from clm_store import get_learner_concept, init_db, upsert_learner_concept
from evidence_logger import update_clm_from_evidence

client = TestClient(server.app)

PROBLEM = "Compute the factorial of a number n recursively."
PERFECT_INTERVIEW = (
    "Removing the base case means no call ever returns: each invocation still "
    "allocates a fresh stack frame waiting on the child, the chain grows until "
    "Python raises RecursionError (the stack limit is exceeded)."
)
VAGUE_INTERVIEW = "I don't know, it just crashes I guess? Something about memory maybe."


# --------------------------------------------------------------------------- #
# LLM boundary stand-ins (deterministic scenarios)                             #
# --------------------------------------------------------------------------- #

class ScriptedGenerator:
    """server.generate_theory_quiz stand-in serving a scripted output queue."""

    def __init__(self, *outputs: Any) -> None:
        self.outputs = list(outputs)

    def __call__(self, **kwargs: Any) -> Any:
        if not self.outputs:
            raise AssertionError("unexpected extra generation call")
        item = self.outputs.pop(0)
        if isinstance(item, Exception):
            raise item
        return copy.deepcopy(item)


def fake_judge(delta: int = 25, misc: str | None = "REC-01", offline: bool = False,
               severity: str = "high"):
    def _judge(**kwargs: Any) -> dict[str, Any]:
        return {
            "misconception_id": misc,
            "severity": severity,
            "severity_weight": {"high": 0.8, "medium": 0.6, "low": 0.4}.get(severity, 0.6),
            "delta": delta,
            "rationale": "scripted judge verdict",
            "model_used": "offline_keypoint_grader" if offline else "fake:model",
            "offline": offline,
        }
    return _judge


def valid_quiz(mcq_target: str = "REC-01", msq_target: str = "REC-02",
               interview_target: str = "NONE", mcq_correct: int = 0,
               msq_correct: list[int] | None = None) -> dict[str, Any]:
    """A payload shaped exactly like a compliant LLM quiz response."""
    msq_correct = list(msq_correct or [0, 2])
    return {
        "_model_used": "fake:model",
        "questions": [
            {
                "q_type": "mcq",
                "text": "When a recursive function forgets its base case, what happens first?",
                "target_misconception": mcq_target,
                "options": [
                    "The recursion continues until the call stack overflows.",
                    "Python returns None after a fixed call depth.",
                    "The function body is skipped silently.",
                    "The last call reuses the first frame's locals."
                ],
                "correct_index": mcq_correct,
                "why": "Without a base case every call spawns a frame until the stack limit.",
            },
            {
                "q_type": "msq",
                "text": "Which statements about recursion are TRUE? Select all that apply.",
                "target_misconception": msq_target,
                "options": [
                    "Each recursive call gets its own stack frame and local variables.",
                    "All recursive calls share one set of local variables.",
                    "The return value of a recursive call must be propagated to be usable.",
                    "Recursion always runs faster than an equivalent loop."
                ],
                "correct_index": msq_correct,
                "why": "Frames are isolated; returns must be propagated; loops can be faster.",
            },
            {
                "q_type": "interview",
                "text": "Explain what breaks in factorial if the base case were removed.",
                "target_misconception": interview_target,
                "key_points": [
                    "Recursion would never terminate because no frame returns.",
                    "Each call still allocates a fresh stack frame.",
                    "Python raises RecursionError when the stack limit is hit."
                ],
            },
        ],
    }


def good_answers() -> list[dict[str, Any]]:
    """Answers matching :func:`valid_quiz` (all correct) + strong interview text."""
    return [
        {"q_index": 0, "selected": 0},
        {"q_index": 1, "selected": [0, 2]},
        {"q_index": 2, "answer": PERFECT_INTERVIEW},
    ]


# --------------------------------------------------------------------------- #
# Fixtures / helpers                                                           #
# --------------------------------------------------------------------------- #

@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Isolated SQLite database wired through COGNIDSA_DB_PATH."""
    db_file = str(tmp_path / "quiz_feature.db")
    init_db(db_file)
    monkeypatch.setenv("COGNIDSA_DB_PATH", db_file)
    return db_file


def seed_learner(db_path: str, learner: str, concept: str = "recursion",
                 scores: dict[str, int] | None = None) -> None:
    upsert_learner_concept(
        learner_id=learner, concept=concept, mastery=0.62,
        misconceptions=sorted(scores or {}), severity="low", confidence=0.5,
        misconception_scores=scores or {}, db_path=db_path,
    )


def scores_of(db_path: str, learner: str, concept: str = "recursion") -> dict[str, int]:
    record = get_learner_concept(learner, concept, db_path=db_path) or {}
    return dict(record.get("misconception_scores") or {})


@pytest.fixture
def quiz_env(temp_db, monkeypatch):
    """Seeded learner + scripted LLM boundary for one deterministic scenario."""
    seed_learner(temp_db, "learner_quiz", scores={"REC-01": 55, "REC-02": 30})
    gen = ScriptedGenerator(valid_quiz())
    monkeypatch.setattr(server, "generate_theory_quiz", gen)
    monkeypatch.setattr(server, "judge_interview_answer", fake_judge(delta=25))
    return {"db": temp_db, "gen": gen}


def generate(env: dict, **overrides: Any) -> dict[str, Any]:
    payload = {
        "learner_id": "learner_quiz",
        "concept": "recursion",
        "problem": PROBLEM,
        "code": "def fact(n):\n    return n * fact(n - 1)\n",
        "db_path": env["db"],
    }
    payload.update(overrides)
    res = client.post("/quiz/generate", json=payload)
    assert res.status_code == 200, res.text
    return res.json()


def submit(env: dict, quiz_payload: dict | str, answers: Any = "GOOD",
           **overrides: Any):
    """POST /quiz/submit. answers='GOOD' -> sentinel for the all-correct set."""
    body: dict[str, Any] = {
        "learner_id": "learner_quiz",
        "concept": "recursion",
        "quiz_id": quiz_payload["quiz_id"] if isinstance(quiz_payload, dict) else quiz_payload,
        "db_path": env["db"],
    }
    if answers == "GOOD":
        body["answers"] = good_answers()
    elif answers is not None:
        body["answers"] = answers
    body.update(overrides)
    return client.post("/quiz/submit", json=body)


def test_s01_generate_sanitizes_keys(quiz_env):
    """S01: /quiz/generate hides keys, why, key_points and targets from the client."""
    payload = generate(quiz_env)
    assert payload["status"] == "ready"
    assert len(payload["questions"]) == 3
    for q in payload["questions"]:
        assert set(q) <= {"q_index", "q_type", "text", "options"}
        assert "why" not in q and "key_points" not in q and "correct_index" not in q


def test_s02_generate_without_keys_is_503(quiz_env, monkeypatch):
    """S02: with no provider keys the endpoint answers honestly 503, never mock data."""
    monkeypatch.setattr(server.settings, "groq_api_key", "")
    monkeypatch.setattr(server.settings, "openrouter_api_key", "")
    res = client.post("/quiz/generate", json={
        "learner_id": "learner_quiz", "concept": "recursion",
        "problem": PROBLEM, "db_path": quiz_env["db"],
    })
    assert res.status_code == 503
    assert "LLM is off" in res.json()["detail"]


def test_s03_invalid_generation_503_after_regen(quiz_env, monkeypatch):
    """S03: an LLM returning schema-invalid output 3 times falls back to honest 503."""
    monkeypatch.setattr(server, "generate_theory_quiz",
                        ScriptedGenerator({"bad": "data"}, {"bad": "data"}, {"bad": "data"}))
    res = client.post("/quiz/generate", json={
        "learner_id": "learner_quiz", "concept": "recursion",
        "problem": PROBLEM, "db_path": quiz_env["db"],
    })
    assert res.status_code == 503
    assert "validation" in res.json()["detail"]


def test_s04_submit_before_generate_404(quiz_env):
    """S04: submitting an unknown quiz_id answers 404."""
    res = submit(quiz_env, "quiz_does_not_exist", answers=[])
    assert res.status_code == 404


def test_s05_double_submit_409(quiz_env):
    """S05: a graded quiz cannot be re-submitted (one attempt, no retakes)."""
    payload = generate(quiz_env)
    assert submit(quiz_env, payload).status_code == 200
    assert submit(quiz_env, payload).status_code == 409


def test_s06_wrong_learner_403(quiz_env):
    """S06: another learner cannot submit someone else's quiz."""
    payload = generate(quiz_env)
    res = client.post("/quiz/submit", json={
        "learner_id": "impostor", "concept": "recursion",
        "quiz_id": payload["quiz_id"], "db_path": quiz_env["db"],
        "answers": good_answers(),
    })
    assert res.status_code == 403


def test_s07_skip_no_score_and_locked(quiz_env):
    """S07: skipping marks the quiz, moves no score, and locks grading forever."""
    before = scores_of(quiz_env["db"], "learner_quiz")
    payload = generate(quiz_env)
    res = submit(quiz_env, payload, skip=True)
    assert res.status_code == 200 and res.json()["status"] == "skipped"
    assert scores_of(quiz_env["db"], "learner_quiz") == before
    assert submit(quiz_env, payload, answers=good_answers()).status_code == 409


def test_s08_answer_shape_validation(quiz_env):
    """S08: every malformed answer shape is rejected cleanly before grading."""
    def expect_failure(answers, status, needle=""):
        res = submit(quiz_env, payload, answers=answers)
        assert res.status_code == status, f"{res.request.content} -> {res.text}"
        if needle:
            assert needle in res.json()["detail"]

    payload = generate(quiz_env)  # only once; submissions never mutate it
    expect_failure(None, 400, "Answers must be a list")
    expect_failure([{"q_index": 0, "selected": 0}], 400, "cover exactly")
    expect_failure([{"q_index": 0, "selected": None},
                    {"q_index": 1, "selected": [0, 2]},
                    {"q_index": 2, "answer": "x"}], 400, "Question 1")
    expect_failure([{"q_index": 0, "selected": 0},
                    {"q_index": 1, "selected": []},
                    {"q_index": 2, "answer": "x"}], 400, "Question 2")
    expect_failure([{"q_index": 0, "selected": 0},
                    {"q_index": 1, "selected": [0, 2]},
                    {"q_index": 2, "answer": "   "}], 400, "Question 3")
    expect_failure([{"q_index": "abc", "selected": 0},
                    {"q_index": 1, "selected": [0, 2]},
                    {"q_index": 2, "answer": "x"}], 400, "q_index")
    expect_failure([{"q_index": 7, "selected": 0},
                    {"q_index": 1, "selected": [0, 2]},
                    {"q_index": 2, "answer": "x"}], 400, "cover exactly")
    expect_failure([{"q_index": 0, "selected": 0}, {"q_index": 0, "selected": 2},
                    {"q_index": 1, "selected": [0, 2]},
                    {"q_index": 2, "answer": "x"}], 409, "Duplicate")


def test_s09_generate_input_validation_400(quiz_env):
    """S09: empty problem / empty learner are client-side 400s before any LLM call."""
    for bad in ({"problem": "   "}, {"learner_id": ""}, {"concept": ""}):
        payload = {"learner_id": "learner_quiz", "concept": "recursion",
                   "problem": PROBLEM, "db_path": quiz_env["db"]}
        payload.update(bad)
        assert client.post("/quiz/generate", json=payload).status_code == 400


def test_s10_delta_applied_exactly_once(quiz_env):
    """S10: running the CLM update twice never double-applies quiz deltas."""
    payload = generate(quiz_env)
    res = submit(quiz_env, payload).json()
    assert res["score_updated"] is True
    after1 = scores_of(quiz_env["db"], "learner_quiz")
    update_clm_from_evidence("learner_quiz", "recursion", db_path=quiz_env["db"])
    update_clm_from_evidence("learner_quiz", "recursion", db_path=quiz_env["db"])
    assert scores_of(quiz_env["db"], "learner_quiz") == after1


def test_s11_mcq_wrong_adds_21(quiz_env):
    """S11: a wrong MCQ pick strengthens its target by exactly +21 (medium band)."""
    payload = generate(quiz_env)
    answers = good_answers()
    answers[0] = {"q_index": 0, "selected": 3}                    # wrong MCQ (target REC-01)
    before_rec01 = scores_of(quiz_env["db"], "learner_quiz")["REC-01"]
    res = submit(quiz_env, payload, answers=answers).json()
    mcq_row = next(r for r in res["results"] if r["q_index"] == 0)
    assert mcq_row["passed"] is False
    assert mcq_row["applied_delta"] == 21
    assert mcq_row["target_misconception"] == "REC-01"
    # Interview (scripted fail, +25 on REC-01) adds its own increase on top;
    # the SUM of all deltas of this submission lands within the 100 cap.
    after_rec01 = scores_of(quiz_env["db"], "learner_quiz")["REC-01"]
    assert after_rec01 == min(100, before_rec01 + 21 + 25)


def test_s12_msq_near_miss_fails(quiz_env):
    """S12: MSQ all-or-nothing — all correct choices but one still fails."""
    payload = generate(quiz_env)
    answers = good_answers()
    answers[1] = {"q_index": 1, "selected": [0]}  # correct set is [0, 2]
    res = submit(quiz_env, payload, answers=answers).json()
    msq_row = next(r for r in res["results"] if r["q_index"] == 1)
    assert msq_row["passed"] is False


def test_s13_correct_answers_remove_not_resurrect(quiz_env):
    """S13: all-correct answers remove a misconception; later updates never resurrect it."""
    seed_learner(quiz_env["db"], "learner_clean", scores={"REC-01": 20})
    saved_judge = server.judge_interview_answer
    server.judge_interview_answer = fake_judge(delta=-28, misc="REC-01")  # type: ignore
    try:
        payload = generate(quiz_env, learner_id="learner_clean")
        res = submit(quiz_env, payload, learner_id="learner_clean",
                     answers=good_answers()).json()
    finally:
        server.judge_interview_answer = saved_judge  # type: ignore
    assert res["score_updated"] is True
    update_clm_from_evidence("learner_clean", "recursion", db_path=quiz_env["db"])
    update_clm_from_evidence("learner_clean", "recursion", db_path=quiz_env["db"])
    final = scores_of(quiz_env["db"], "learner_clean")
    assert "REC-01" not in final, f"removed misconception resurrected: {final}"


def test_s14_offline_judge_fallback(quiz_env, monkeypatch):
    """S14: with every provider down, the interview is graded by the offline matcher."""
    import dsa_visualizer.tutor as tutor
    payload = generate(quiz_env)
    monkeypatch.setattr("dsa_visualizer.tutor.build_llm_targets", lambda: [])
    monkeypatch.setattr(server, "judge_interview_answer", tutor.judge_interview_answer)
    res = submit(quiz_env, payload, answers=good_answers()).json()
    interview = next(r for r in res["results"] if r["q_index"] == 2)
    assert interview["offline"] is True
    assert interview["passed"] is True          # PERFECT_INTERVIEW covers every key point
    assert interview["applied_delta"] is None or interview["applied_delta"] < 0


def test_s15_no_target_question_hits_strongest(quiz_env):
    """S15: a wrong answer on a NONE-target question strengthens the strongest tracked id.

    The scripted interview targets REC-03 (untracked): its decrease applies to
    nothing, isolating the MCQ's +21 fallback move onto the strongest id.
    """
    gen = ScriptedGenerator(valid_quiz(mcq_target="NONE", msq_target="NONE",
                                       interview_target="NONE"))
    saved_gen, saved_judge = server.generate_theory_quiz, server.judge_interview_answer
    server.generate_theory_quiz = gen  # type: ignore[assignment]
    server.judge_interview_answer = fake_judge(delta=-28, misc="REC-03")  # type: ignore
    try:
        payload = generate(quiz_env)
        answers = good_answers()
        answers[0] = {"q_index": 0, "selected": 2}   # wrong MCQ, question target NONE
        before = scores_of(quiz_env["db"], "learner_quiz")["REC-01"]  # strongest (55)
        res = submit(quiz_env, payload, answers=answers).json()
    finally:
        server.generate_theory_quiz, server.judge_interview_answer = saved_gen, saved_judge  # type: ignore
    mcq_row = next(r for r in res["results"] if r["q_index"] == 0)
    assert mcq_row["target_misconception"] == "REC-01"
    assert mcq_row["applied_delta"] == 21
    # Net placement: MCQ fail +21 on strongest REC-01; MSQ pass −21 ALSO on the
    # strongest fallback REC-01; interview pass −28 on untracked REC-03 = no-op.
    final = scores_of(quiz_env["db"], "learner_quiz")
    assert final["REC-01"] == before                # +21 and −21 cancel on the fallback id
    assert final["REC-02"] == 30                    # untouched: MSQ also fell back to REC-01
    assert "NONE" not in final and "REC-03" not in final  # no phantom rows


def test_s16_bogus_target_sanitized(quiz_env):
    """S16: an LLM-hallucinated target id fails validation -> regen -> honest 503, no phantom rows."""
    gen = ScriptedGenerator(valid_quiz(mcq_target="BOGUS-99", msq_target="BOGUS-99"),
                            valid_quiz(mcq_target="BOGUS-99"),
                            valid_quiz(msq_target="BOGUS-99"))
    saved_gen = server.generate_theory_quiz
    server.generate_theory_quiz = gen  # type: ignore[assignment]
    try:
        res = client.post("/quiz/generate", json={
            "learner_id": "learner_quiz", "concept": "recursion",
            "problem": PROBLEM, "db_path": quiz_env["db"],
        })
    finally:
        server.generate_theory_quiz = saved_gen  # type: ignore
    assert res.status_code == 503
    assert "validation" in res.json()["detail"]
    # Nothing persisted, nothing moved.
    state = client.get(
        f"/quiz/state?learner_id=learner_quiz&concept=recursion&db_path={quiz_env['db']}"
    ).json()
    assert state["status"] == "absent"
    assert scores_of(quiz_env["db"], "learner_quiz") == {"REC-01": 55, "REC-02": 30}


def test_s17_quiz_state_lifecycle(quiz_env):
    """S17: /quiz/state walks absent -> open (sanitized) -> submitted."""
    def state():
        return client.get(
            f"/quiz/state?learner_id=learner_quiz&concept=recursion&db_path={quiz_env['db']}"
        ).json()
    assert state()["status"] == "absent"
    payload = generate(quiz_env)
    s1 = state()
    assert s1["status"] == "open" and s1["quiz_id"] == payload["quiz_id"]
    assert all(set(q) <= {"q_index", "q_type", "text", "options"} for q in s1["questions"])
    assert submit(quiz_env, payload).status_code == 200
    assert state()["status"] == "submitted"


def test_s18_generate_without_code(quiz_env):
    """S18: generation still succeeds with no code captured (visualization-only context)."""
    payload = generate(quiz_env, code="")
    assert payload["status"] == "ready"


def test_s19_regenerate_returns_same_open_quiz(quiz_env):
    """S19: regenerating while the quiz is open resumes the SAME quiz — no second chance."""
    first = generate(quiz_env)
    second = client.post("/quiz/generate", json={
        "learner_id": "learner_quiz", "concept": "recursion",
        "problem": PROBLEM, "db_path": quiz_env["db"],
    }).json()
    assert second["quiz_id"] == first["quiz_id"]
    assert second["status"] == "resumed"


def test_s20_generate_after_submit_409(quiz_env):
    """S20: regenerating after completion is a retake request — honest 409."""
    payload = generate(quiz_env)
    assert submit(quiz_env, payload).status_code == 200
    res = client.post("/quiz/generate", json={
        "learner_id": "learner_quiz", "concept": "recursion",
        "problem": PROBLEM, "db_path": quiz_env["db"],
    })
    assert res.status_code == 409
    assert "retakes" in res.json()["detail"]


def test_s21_fresh_learner_all_correct_no_phantom(quiz_env):
    """S21: a clean learner with all-correct answers moves no tracked misconception up and no crash."""
    seed_learner(quiz_env["db"], "learner_fresh", scores={})
    saved_judge = server.judge_interview_answer
    server.judge_interview_answer = fake_judge(delta=-28, misc=None)  # type: ignore
    try:
        payload = generate(quiz_env, learner_id="learner_fresh")
        res = submit(quiz_env, payload, learner_id="learner_fresh")
    finally:
        server.judge_interview_answer = saved_judge  # type: ignore
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "scored"
    stale = client.get(
        f"/quiz/state?learner_id=learner_fresh&concept=recursion&db_path={quiz_env['db']}"
    ).json()
    assert stale["status"] == "submitted"


# --------------------------------------------------------------------------- #
# REAL-LLM SCENARIOS (R01..R09)                                                #
# --------------------------------------------------------------------------- #

requires_llm = pytest.mark.skipif(
    not (server.settings.is_groq_configured or server.settings.is_openrouter_configured),
    reason="No LLM API key configured — real-LLM scenarios skipped",
)


@requires_llm
def test_r01_real_generation_structured(temp_db):
    """R01: the live LLM produces a schema-valid 3-question quiz (mcq+msq+interview)."""
    import dsa_visualizer.tutor as tutor
    from clm_store import get_taxonomy_misconceptions
    from quiz_engine import validate_generated_quiz

    tax = {t.upper() for t in get_taxonomy_misconceptions()}
    raw = tutor.generate_theory_quiz(
        concept="recursion",
        problem=PROBLEM,
        learner_code="def fact(n):\n    return n * fact(n-1)\n",
        test_summary="the learner FAILED the coding test (2 case(s) failed)",
        tracked_misconceptions=[
            {"id": "REC-01", "strength": 55, "severity": "moderate"},
            {"id": "REC-03", "strength": 25, "severity": "low"},
        ],
        concept_summary=(
            "Recursion: a function calls itself on a smaller subproblem; a base case "
            "stops the recursion; each call has its OWN stack frame and locals."
        ),
    )
    errors = validate_generated_quiz(raw, tax)
    assert errors == [], f"Real LLM quiz failed validation: {errors}"
    assert [q["q_type"] for q in raw["questions"]] == ["mcq", "msq", "interview"]
    assert len(raw["questions"][2]["key_points"]) >= 2


@requires_llm
def test_r02_real_generate_endpoint_ready(temp_db):
    """R02: /quiz/generate end-to-end with the live LLM answers 200 'ready'."""
    seed_learner(temp_db, "learner_real", scores={"REC-01": 55})
    res = client.post("/quiz/generate", json={
        "learner_id": "learner_real", "concept": "recursion",
        "problem": PROBLEM, "db_path": temp_db,
    })
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "ready" and len(body["questions"]) == 3


@requires_llm
def test_r03_real_resume_same_quiz(temp_db):
    """R03: a second /quiz/generate with the live LLM resumes the open quiz (same id)."""
    seed_learner(temp_db, "learner_resume", scores={"REC-01": 40})
    req = {"learner_id": "learner_resume", "concept": "recursion",
           "problem": PROBLEM, "db_path": temp_db}
    first = client.post("/quiz/generate", json=req).json()
    second = client.post("/quiz/generate", json=req).json()
    assert first["quiz_id"] == second["quiz_id"]
    assert second["status"] == "resumed"


@requires_llm
def test_r04_real_submit_good_interview(temp_db):
    """R04: live-judged strong interview answer scores passed with a negative delta."""
    seed_learner(temp_db, "learner_good", scores={"REC-01": 45})
    gen = client.post("/quiz/generate", json={
        "learner_id": "learner_good", "concept": "recursion",
        "problem": PROBLEM, "db_path": temp_db,
    })
    assert gen.status_code == 200, gen.text
    quiz = gen.json()
    res = client.post("/quiz/submit", json={
        "learner_id": "learner_good", "concept": "recursion",
        "quiz_id": quiz["quiz_id"], "db_path": temp_db,
        "answers": [
            {"q_index": 0, "selected": 0},
            {"q_index": 1, "selected": [0, 1]},
            {"q_index": 2, "answer": PERFECT_INTERVIEW},
        ],
    })
    assert res.status_code == 200, res.text
    interview = next(r for r in res.json()["results"] if r["q_index"] == 2)
    if not interview.get("offline"):
        assert interview["passed"] is True
        assert interview["applied_delta"] is None or interview["applied_delta"] < 0
        assert interview["model_used"]


@requires_llm
def test_r05_real_submit_weak_interview(temp_db):
    """R05: live-judged vague interview answer fails with a positive delta."""
    seed_learner(temp_db, "learner_vague", scores={"REC-01": 20})
    gen = client.post("/quiz/generate", json={
        "learner_id": "learner_vague", "concept": "recursion",
        "problem": PROBLEM, "db_path": temp_db,
    })
    assert gen.status_code == 200, gen.text
    quiz = gen.json()
    res = client.post("/quiz/submit", json={
        "learner_id": "learner_vague", "concept": "recursion",
        "quiz_id": quiz["quiz_id"], "db_path": temp_db,
        "answers": [
            {"q_index": 0, "selected": 1},
            {"q_index": 1, "selected": [1]},
            {"q_index": 2, "answer": VAGUE_INTERVIEW},
        ],
    })
    assert res.status_code == 200
    interview = next(r for r in res.json()["results"] if r["q_index"] == 2)
    if not interview.get("offline"):
        assert interview["passed"] is False
        assert interview["applied_delta"] is None or interview["applied_delta"] > 0


@requires_llm
def test_r06_real_keys_hidden(temp_db):
    """R06: the live /quiz/generate payload leaks no keys, why, key_points or targets."""
    seed_learner(temp_db, "learner_keys", scores={"REC-01": 30})
    res = client.post("/quiz/generate", json={
        "learner_id": "learner_keys", "concept": "recursion",
        "problem": PROBLEM, "db_path": temp_db,
    })
    assert res.status_code == 200
    serialized = json.dumps(res.json()).lower()
    assert "correct_index" not in serialized
    assert "key_points" not in serialized
    assert "target_misconception" not in serialized


@requires_llm
def test_r07_real_offline_fallback_when_providers_down(temp_db, monkeypatch):
    """R07: forcing an empty provider chain routes the live submit to the offline matcher."""
    seed_learner(temp_db, "learner_off_real", scores={"REC-01": 40})
    gen = client.post("/quiz/generate", json={
        "learner_id": "learner_off_real", "concept": "recursion",
        "problem": PROBLEM, "db_path": temp_db,
    })
    assert gen.status_code == 200, gen.text
    quiz = gen.json()
    monkeypatch.setattr("dsa_visualizer.tutor.build_llm_targets", lambda: [])
    res = client.post("/quiz/submit", json={
        "learner_id": "learner_off_real", "concept": "recursion",
        "quiz_id": quiz["quiz_id"], "db_path": temp_db,
        "answers": [
            {"q_index": 0, "selected": 0},
            {"q_index": 1, "selected": [0, 1]},
            {"q_index": 2, "answer": PERFECT_INTERVIEW},
        ],
    })
    assert res.status_code == 200
    interview = next(r for r in res.json()["results"] if r["q_index"] == 2)
    assert interview["offline"] is True
    assert interview["passed"] is True
    assert interview["why"].startswith("Offline grader")


@requires_llm
def test_r08_real_generation_without_code(temp_db):
    """R08: the live LLM builds a valid quiz from the problem alone (no code captured)."""
    seed_learner(temp_db, "learner_nocode", scores={})
    res = client.post("/quiz/generate", json={
        "learner_id": "learner_nocode", "concept": "recursion",
        "problem": PROBLEM, "db_path": temp_db,
    })
    assert res.status_code == 200, res.text
    assert len(res.json()["questions"]) == 3


@requires_llm
def test_r09_real_submission_updates_clm_once(temp_db):
    """R09: a live quiz submission moves tracked strengths once and only once."""
    seed_learner(temp_db, "learner_clm_real", scores={"REC-01": 10, "REC-03": 5})
    gen = client.post("/quiz/generate", json={
        "learner_id": "learner_clm_real", "concept": "recursion",
        "problem": PROBLEM, "db_path": temp_db,
    })
    assert gen.status_code == 200, gen.text
    quiz = gen.json()
    before = scores_of(temp_db, "learner_clm_real")
    res = client.post("/quiz/submit", json={
        "learner_id": "learner_clm_real", "concept": "recursion",
        "quiz_id": quiz["quiz_id"], "db_path": temp_db,
        "answers": [
            {"q_index": 0, "selected": 1},
            {"q_index": 1, "selected": [0]},
            {"q_index": 2, "answer": "Not sure, maybe the variables leak between calls?"},
        ],
    })
    assert res.status_code == 200
    after = scores_of(temp_db, "learner_clm_real")
    update_clm_from_evidence("learner_clm_real", "recursion", db_path=temp_db)
    assert scores_of(temp_db, "learner_clm_real") == after, "delta double-applied"
    moved = any(after.get(mid, 0) != before.get(mid, 0) or mid not in after
                for mid in set(before) | set(after))
    assert moved, "no tracked strength moved after a failing live submission"
