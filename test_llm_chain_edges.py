"""Edge-case tests for the LLM chain, tutor routing, test-gen budget and quiz state.

These are fully deterministic: every test either stubs the LLM clients or works
on an isolated temp SQLite DB. No network access happens.

Covers the failure modes found during the 2026-11-11 session:
- per-model rate-limit cooldown parsing / capping / expiry / isolated buckets
- invoke_chain failover (429 -> immediate next model), empty-content handling,
  chain exhaustion -> honest "LLM is off" error
- build_llm_targets ordering (Groq primary w/ per-model options, OpenRouter tail)
- ask_tutor_llm provider-aware routing (OpenRouter slugs must go to OpenRouter,
  NOT to the Groq endpoint — the "404 wall in the terminal" bug)
- generate_test_suite per-provider deadlines + 75s global budget -> template
  fallback (the "test takes too long" bug)
- /quiz/state edge cases (absent / submitted w-o results / skipped / unknown)
"""
import json
import os
import sqlite3
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import dsa_visualizer.llm as llm
import dsa_visualizer.tutor as tutor


class FakeResponse:
    def __init__(self, content):
        self.content = content


class FakeLLM:
    """Minimal stand-in for a ChatOpenAI client."""
    def __init__(self, content=None, exc=None):
        self.content = content
        self.exc = exc
        self.invoke_calls = 0

    def invoke(self, messages):
        self.invoke_calls += 1
        if self.exc is not None:
            raise self.exc
        return FakeResponse(self.content)


# ---------------------------------------------------------------------------
# note_rate_limit / is_model_cooled — per-model cooldown edges
# ---------------------------------------------------------------------------

class TestCooldownEdges:
    def setup_method(self):
        llm._model_cooldown.clear()

    def teardown_method(self):
        llm._model_cooldown.clear()

    def test_parses_groq_try_again_hint(self):
        secs = llm.note_rate_limit("groq", "m", RuntimeError("Please try again in 5.318s"))
        assert secs == pytest.approx(5.318)
        assert llm.is_model_cooled("groq", "m")

    def test_parses_retry_after_hint(self):
        secs = llm.note_rate_limit("openrouter", "m", RuntimeError("HTTP 429 Retry-After: 12"))
        assert secs == pytest.approx(12.0)

    def test_four29_without_hint_gets_default(self):
        secs = llm.note_rate_limit("groq", "m", RuntimeError("Error code: 429 - too many requests"))
        assert secs == llm._COOLDOWN_DEFAULT_S == 20.0

    def test_huge_hint_is_capped(self):
        secs = llm.note_rate_limit("groq", "m", RuntimeError("Please try again in 900s"))
        assert secs == llm._COOLDOWN_CAP_S == 60.0

    def test_non_rate_limit_error_is_ignored(self):
        assert llm.note_rate_limit("groq", "m", RuntimeError("Error code: 404 - model not found")) is None
        assert not llm.is_model_cooled("groq", "m")

    def test_buckets_are_per_model(self):
        llm.note_rate_limit("groq", "openai/gpt-oss-120b", RuntimeError("Error code: 429"))
        # A DIFFERENT Groq model keeps its own 8k TPM bucket — not parked.
        assert llm.is_model_cooled("groq", "openai/gpt-oss-120b")
        assert not llm.is_model_cooled("groq", "openai/gpt-oss-20b")
        assert not llm.is_model_cooled("openrouter", "openai/gpt-oss-120b")

    def test_expired_cooldown_is_not_cooled(self):
        llm._model_cooldown[llm._cooldown_key("groq", "m")] = -1.0  # long past
        assert not llm.is_model_cooled("groq", "m")


# ---------------------------------------------------------------------------
# build_llm_targets — canonical ordering
# ---------------------------------------------------------------------------

class _FakeSettings:
    """Stands in for Settings (its is_*_configured are read-only properties)."""
    def __init__(self, groq=True, openrouter=True, llm_model=""):
        self.is_groq_configured = groq
        self.is_openrouter_configured = openrouter
        self.llm_model = llm_model
        self.groq_model = "openai/gpt-oss-120b"
        self.llm_provider = "groq"


class TestBuildTargets:
    def test_order_and_options(self, monkeypatch):
        monkeypatch.setattr(llm, "GROQ_MODEL_CHAIN", ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"])
        monkeypatch.setattr(llm, "OPENROUTER_MODEL_CHAIN", ["b:free", "a:free"])
        monkeypatch.setattr(llm, "settings", _FakeSettings(llm_model="a:free"))
        targets = llm.build_llm_targets()
        assert [t[0] for t in targets] == ["groq", "groq", "groq", "openrouter", "openrouter"]
        assert [t[1] for t in targets] == [
            "openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b", "a:free", "b:free",
        ]
        # gpt-oss models carry their own reasoning option; others none
        assert targets[0][2] == {"reasoning_effort": "low"}
        assert targets[2][2] == {}
        assert targets[3][2] == {}
        # settings.llm_model is promoted to the front of the OpenRouter tail
        assert targets[3][1] == "a:free"

    def test_provider_absent_is_dropped(self, monkeypatch):
        monkeypatch.setattr(llm, "GROQ_MODEL_CHAIN", ["openai/gpt-oss-120b"])
        monkeypatch.setattr(llm, "OPENROUTER_MODEL_CHAIN", ["a:free"])
        monkeypatch.setattr(llm, "settings", _FakeSettings(groq=False, llm_model=""))
        targets = llm.build_llm_targets()
        assert [(p, m) for p, m, _ in targets] == [("openrouter", "a:free")]


# ---------------------------------------------------------------------------
# invoke_chain — failover / empty content / exhaustion
# ---------------------------------------------------------------------------

def _patch_chain(monkeypatch, targets, clients_by_model):
    """Patch build_llm_targets + get_llm inside llm so invoke_chain uses fakes.

    ``clients_by_model`` maps model name -> FakeLLM (reused across retries).
    """
    monkeypatch.setattr(llm, "build_llm_targets", lambda: targets)
    created = []
    def fake_get_llm(temperature=0.2, max_tokens=7000, model=None, timeout=None,
                     provider=None, model_kwargs=None):
        created.append((provider, model, model_kwargs))
        return clients_by_model[model]
    monkeypatch.setattr(llm, "get_llm", fake_get_llm)
    return created


class TestInvokeChain:
    def setup_method(self):
        llm._model_cooldown.clear()

    def teardown_method(self):
        llm._model_cooldown.clear()

    TARGETS = [
        ("groq", "model-a", {}),
        ("groq", "model-b", {}),
        ("openrouter", "model-c", {}),
    ]

    def test_429_fails_over_immediately_to_next_model(self, monkeypatch):
        clients = {
            "model-a": FakeLLM(exc=RuntimeError("Error code: 429 - rate limit reached")),
            "model-b": FakeLLM(content='{"ok": 2}'),
        }
        created = _patch_chain(monkeypatch, self.TARGETS, clients)
        text, provider, model = llm.invoke_chain(self.TARGETS, [("user", "hi")])
        assert text == '{"ok": 2}'
        assert (provider, model) == ("groq", "model-b")
        # model-a was tried exactly once (429 => its own bucket parked, no retry)
        assert clients["model-a"].invoke_calls == 1
        # no third target touched after success
        assert (created[-1][0], created[-1][1]) == ("groq", "model-b")

    def test_empty_content_moves_to_next_candidate(self, monkeypatch):
        clients = {
            "model-a": FakeLLM(content=""),      # empty -> treated as failure
            "model-b": FakeLLM(content="fine"),
        }
        _patch_chain(monkeypatch, self.TARGETS, clients)
        text, provider, model = llm.invoke_chain(self.TARGETS, [("user", "hi")])
        assert text == "fine" and model == "model-b"

    def test_exhaustion_raises_honest_llm_off_error(self, monkeypatch):
        clients = {m: FakeLLM(exc=RuntimeError("boom")) for m in ("model-a", "model-b", "model-c")}
        _patch_chain(monkeypatch, self.TARGETS, clients)
        with pytest.raises(llm.LLMUnavailableError) as ei:
            llm.invoke_chain(self.TARGETS, [("user", "hi")])
        msg = str(ei.value)
        assert "LLM is off" in msg
        # names every target in the chain so debugging is possible
        assert "groq/model-a" in msg and "openrouter/model-c" in msg

    def test_empty_target_chain_raises(self, monkeypatch):
        _patch_chain(monkeypatch, [], {})
        with pytest.raises(llm.LLMUnavailableError):
            llm.invoke_chain([], [("user", "hi")])

    def test_cooled_model_is_skipped_then_returned_to_later(self, monkeypatch):
        llm.note_rate_limit("groq", "model-a", RuntimeError("Please try again in 0.05s"))
        clients = {
            "model-b": FakeLLM(content="from-b"),
        }
        _patch_chain(monkeypatch, self.TARGETS, clients)
        text, provider, model = llm.invoke_chain(self.TARGETS, [("user", "hi")])
        assert model == "model-b"
        # after the short cooldown expires, model-a is no longer parked
        import time as _time
        _time.sleep(0.06)
        assert not llm.is_model_cooled("groq", "model-a")


# ---------------------------------------------------------------------------
# ask_tutor_llm — provider-aware routing (the "404 wall" bug)
# ---------------------------------------------------------------------------

class TestTutorRouting:
    def setup_method(self):
        llm._model_cooldown.clear()

    def teardown_method(self):
        llm._model_cooldown.clear()

    TARGETS = [
        ("groq", "openai/gpt-oss-120b", {"reasoning_effort": "low"}),
        ("openrouter", "nvidia/nemotron-3.5-lightning:free", {}),
    ]

    def test_openrouter_slug_gets_openrouter_provider(self, monkeypatch):
        """A tutor reply must be requested at the RIGHT endpoint per model."""
        clients = {
            "openai/gpt-oss-120b": FakeLLM(content="safe"),  # invalid reply -> rotate
            "nvidia/nemotron-3.5-lightning:free": FakeLLM(content="The base case stops recursion."),
        }
        created = _patch_chain(monkeypatch, self.TARGETS, clients)
        reply = tutor.ask_tutor_llm("sys", "user")
        assert reply == "The base case stops recursion."
        # first call: groq endpoint for the groq model
        assert created[0] == ("groq", "openai/gpt-oss-120b", {"reasoning_effort": "low"})
        # second call: OPENROUTER endpoint for the OpenRouter slug (was sent to
        # Groq before the fix -> 404 wall in the terminal)
        assert created[1][0] == "openrouter"
        assert created[1][1] == "nvidia/nemotron-3.5-lightning:free"

    def test_cooled_groq_model_skipped(self, monkeypatch):
        llm.note_rate_limit("groq", "openai/gpt-oss-120b", RuntimeError("Error code: 429"))
        clients = {"nvidia/nemotron-3.5-lightning:free": FakeLLM(content="A good tutor reply!")}
        created = _patch_chain(monkeypatch, self.TARGETS, clients)
        reply = tutor.ask_tutor_llm("sys", "user")
        assert reply == "A good tutor reply!"
        # parked groq model never constructed
        assert all(c[1] != "openai/gpt-oss-120b" for c in created)

    def test_429_in_tutor_loop_parks_only_that_model(self, monkeypatch):
        clients = {
            "openai/gpt-oss-120b": FakeLLM(exc=RuntimeError("Error code: 429 - TPM")),
            "nvidia/nemotron-3.5-lightning:free": FakeLLM(content="All right, here is the answer."),
        }
        _patch_chain(monkeypatch, self.TARGETS, clients)
        reply = tutor.ask_tutor_llm("sys", "user")
        assert reply.startswith("All right")
        assert llm.is_model_cooled("groq", "openai/gpt-oss-120b")
        assert not llm.is_model_cooled("openrouter", "nvidia/nemotron-3.5-lightning:free")


# ---------------------------------------------------------------------------
# generate_test_suite — deadlines + global budget -> template fallback
# ---------------------------------------------------------------------------

class TestTestGenBudget:
    def _stub_env(self, monkeypatch):
        """Stub tutor helpers so no network happens; return capture lists."""
        timeouts = []
        def fake_classifier_llm(model=None, provider_override=None, timeout=8.0,
                                max_tokens=160, model_kwargs=None):
            timeouts.append((provider_override, timeout))
            return object()
        monkeypatch.setattr(tutor, "get_structured_classifier_llm", fake_classifier_llm)
        monkeypatch.setattr(tutor, "is_model_cooled", lambda p, m: False)
        def failing_invoke(llm_obj, messages, deadline_s=None):
            raise RuntimeError("LLM call exceeded its deadline")
        monkeypatch.setattr(tutor, "invoke_with_deadline", failing_invoke)
        monkeypatch.setattr(tutor, "build_llm_targets", lambda: [
            ("groq", "a", {}), ("groq", "b", {}), ("openrouter", "c", {}),
        ])
        return timeouts

    def test_groq_deadline_then_openrouter_deadline(self, monkeypatch):
        self._stub_env(monkeypatch)
        # Fake clock: the started call reads 0, each loop-iteration read adds 2s
        reads = {"n": 0}
        def fake_monotonic():
            reads["n"] += 1
            return (reads["n"] - 1) * 2.0
        monkeypatch.setattr(tutor.time, "monotonic", fake_monotonic)
        suite = tutor.generate_test_suite("sorting", "sort colors")
        assert suite is not None  # reached the template fallback after failures

    def test_budget_exhaustion_uses_template_suite(self, monkeypatch):
        timeouts = self._stub_env(monkeypatch)
        # Fake clock: started=0, then each read jumps far past the budget so the
        # FIRST loop iteration already sees elapsed >= 75s -> immediate fallback.
        reads = {"n": 0}
        def fake_monotonic():
            reads["n"] += 1
            return 0.0 if reads["n"] == 1 else 1000.0
        monkeypatch.setattr(tutor.time, "monotonic", fake_monotonic)
        suite = tutor.generate_test_suite("sorting", "sort colors")
        assert suite is not None
        # The budget break happens BEFORE any LLM client is constructed.
        assert timeouts == []

    def test_deadline_values_per_provider(self, monkeypatch):
        timeouts = self._stub_env(monkeypatch)
        reads = {"n": 0}
        def fake_monotonic():
            reads["n"] += 1
            return (reads["n"] - 1) * 0.5  # tiny elapsed — budget never binds
        monkeypatch.setattr(tutor.time, "monotonic", fake_monotonic)
        suite = tutor.generate_test_suite("sorting", "sort colors")
        assert suite is not None
        groq_timeouts = [t for p, t in timeouts if p == "groq"]
        openrouter_timeouts = [t for p, t in timeouts if p == "openrouter"]
        assert groq_timeouts and all(t == 15.0 for t in groq_timeouts)
        assert openrouter_timeouts and all(t == 12.0 for t in openrouter_timeouts)


# ---------------------------------------------------------------------------
# /quiz/state — finished-quiz payloads (absent / submitted / skipped / unknown)
# ---------------------------------------------------------------------------

@pytest.fixture()
def quiz_db(tmp_path):
    db = str(tmp_path / "quiz_edges.db")
    llm_sql = """
        CREATE TABLE IF NOT EXISTS quiz_sessions (
            quiz_id TEXT PRIMARY KEY,
            learner_id TEXT NOT NULL,
            concept TEXT NOT NULL,
            source_problem TEXT NOT NULL,
            questions_json TEXT NOT NULL,
            keys_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            result_json TEXT,
            context_json TEXT,
            created_at TIMESTAMP NOT NULL
        );
    """
    with sqlite3.connect(db) as conn:
        conn.execute(llm_sql)
    return db


def _seed_quiz(db, quiz_id, status, result=None):
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO quiz_sessions VALUES (?,?,?,?,?,?,?,?,?,?)",
            (quiz_id, "edge_learner", "sorting", "p",
             json.dumps([]), json.dumps([]),
             status, json.dumps(result or {}), json.dumps({}), "2026-01-01"),
        )


class TestQuizStateEdges:
    def _client(self):
        from fastapi.testclient import TestClient
        import server
        return TestClient(server.app)

    def _state(self, client, db):
        return client.get(
            "/quiz/state",
            params={"learner_id": "edge_learner", "concept": "sorting", "db_path": db},
        ).json()

    def test_absent_when_no_rows(self, quiz_db):
        st = self._state(self._client(), quiz_db)
        assert st["status"] == "absent" and st["quiz_id"] is None

    def test_submitted_without_stored_results_is_clean(self, quiz_db):
        _seed_quiz(quiz_db, "qz1", "submitted", result={})  # no "results" key
        st = self._state(self._client(), quiz_db)
        assert st["status"] == "submitted"
        assert st["quiz_id"] == "qz1"
        assert "results" not in st  # no fabricated empty results

    def test_submitted_with_results_returns_them(self, quiz_db):
        _seed_quiz(quiz_db, "qz2", "submitted", result={
            "results": [{"q_index": 0, "q_type": "mcq", "passed": True}],
            "clm_state": {"mastery": 0.6},
        })
        st = self._state(self._client(), quiz_db)
        assert st["status"] == "submitted"
        assert st["results"][0]["passed"] is True
        assert st["clm_state"]["mastery"] == 0.6

    def test_skipped_marks_skipped(self, quiz_db):
        _seed_quiz(quiz_db, "qz3", "skipped", result={"skipped": True})
        st = self._state(self._client(), quiz_db)
        assert st["status"] == "skipped"
        assert st.get("skipped") is True

    def test_open_quiz_returns_sanitized_questions(self, quiz_db):
        _seed_quiz(quiz_db, "qz4", "open", result={})
        st = self._state(self._client(), quiz_db)
        assert st["status"] == "open"
        assert "questions" in st
        assert "keys" not in st  # answer keys never leak to the client

    def test_missing_params_is_absent(self, quiz_db):
        client = self._client()
        st = client.get("/quiz/state").json()
        assert st["status"] == "absent"


# ---------------------------------------------------------------------------
# Per-suite quiz keying: a new coding test unlocks a fresh quiz
# ---------------------------------------------------------------------------

def _canned_quiz_raw():
    """A minimal quiz payload that passes validate_generated_quiz."""
    return {
        "questions": [
            {"q_index": 0, "q_type": "mcq", "text": "Q0?", "options": ["a", "b"],
             "correct_index": 0, "target_misconception": "NONE", "why": "w0"},
            {"q_index": 1, "q_type": "msq", "text": "Q1?", "options": ["a", "b", "c"],
             "correct_index": [0, 1], "target_misconception": "NONE", "why": "w1"},
            {"q_index": 2, "q_type": "interview", "text": "Q2?",
             "key_points": ["kp1"], "target_misconception": "NONE", "why": "w2"},
        ]
    }


@pytest.fixture()
def quiz_api(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import server
    monkeypatch.setattr(server, "generate_theory_quiz", lambda **kw: _canned_quiz_raw())
    monkeypatch.setattr(server, "validate_generated_quiz", lambda raw, ids: [])
    db = str(tmp_path / "quiz_suite.db")
    client = TestClient(server.app)
    return client, db


class TestPerSuiteKeying:
    def _gen(self, client, db, suite_id=None, learner="suite_learner", concept="sorting"):
        body = {"learner_id": learner, "concept": concept, "problem": "p", "code": "x"}
        if suite_id is not None:
            body["suite_id"] = suite_id
        return client.post("/quiz/generate", json={**body, "db_path": db})

    def test_new_suite_unlocks_new_quiz_after_completion(self, quiz_api):
        client, db = quiz_api
        r1 = self._gen(client, db, suite_id="suite_A")
        assert r1.status_code == 200
        q1 = r1.json()
        # submit quiz for suite A (skip counts as "finished")
        s = client.post("/quiz/submit", json={
            "learner_id": "suite_learner", "concept": "sorting",
            "quiz_id": q1["quiz_id"], "skip": True, "db_path": db})
        assert s.status_code == 200
        # same suite again -> 409 (no retake of the SAME quiz)
        r2 = self._gen(client, db, suite_id="suite_A")
        assert r2.status_code == 409
        # a NEW test suite unlocks a fresh quiz
        r3 = self._gen(client, db, suite_id="suite_B")
        assert r3.status_code == 200
        assert r3.json()["quiz_id"] != q1["quiz_id"]

    def test_state_is_suite_scoped(self, quiz_api):
        client, db = quiz_api
        self._gen(client, db, suite_id="suite_A")
        # without suite_id (legacy) the quiz shows up
        st_legacy = client.get("/quiz/state", params={
            "learner_id": "suite_learner", "concept": "sorting", "db_path": db}).json()
        assert st_legacy["status"] == "open"
        # a different suite sees nothing yet
        st_b = client.get("/quiz/state", params={
            "learner_id": "suite_learner", "concept": "sorting",
            "suite_id": "suite_B", "db_path": db}).json()
        assert st_b["status"] == "absent"

    def test_legacy_suiteless_409_is_kept(self, quiz_api):
        client, db = quiz_api
        # suite-less generate + skip -> consumed for the concept
        r1 = self._gen(client, db, suite_id=None)
        assert r1.status_code == 200
        client.post("/quiz/submit", json={
            "learner_id": "suite_learner", "concept": "sorting",
            "quiz_id": r1.json()["quiz_id"], "skip": True, "db_path": db})
        # another suite-less generate must still be blocked
        r2 = self._gen(client, db, suite_id=None)
        assert r2.status_code == 409

    def test_invalid_concept_rejected_before_quiz_creation(self, quiz_api):
        client, db = quiz_api
        r2 = self._gen(client, db, suite_id="suite_X", concept="quantum_magic")
        assert r2.status_code == 400
        assert "Allowed" in r2.json()["detail"]

    def test_alias_concept_is_normalized(self, quiz_api):
        client, db = quiz_api
        r = self._gen(client, db, suite_id="suite_X", concept="arrays")
        assert r.status_code == 200  # "arrays" folded onto arrays_two_pointer

    def test_migration_adds_suite_column_to_legacy_db(self, tmp_path):
        import sqlite3
        import quiz_engine
        db = str(tmp_path / "legacy_quiz.db")
        with sqlite3.connect(db) as conn:
            conn.execute("""
                CREATE TABLE quiz_sessions (
                    quiz_id TEXT PRIMARY KEY, learner_id TEXT NOT NULL,
                    concept TEXT NOT NULL, source_problem TEXT NOT NULL,
                    questions_json TEXT NOT NULL, keys_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open', result_json TEXT,
                    context_json TEXT, created_at TIMESTAMP NOT NULL
                );
            """)
        quiz_engine.init_quiz_db(db)  # migration runs here
        with sqlite3.connect(db) as conn:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(quiz_sessions)").fetchall()]
        assert "suite_id" in cols

    def test_quiz_state_for_learner_suite_filter(self, tmp_path):
        import quiz_engine
        db = str(tmp_path / "filter.db")
        quiz_engine.init_quiz_db(db)
        quiz_engine._load_and_persist_quiz(
            quiz_id="qz_old", learner_id="L", concept="sorting", source_problem="p",
            questions_json="[]", keys_json="[]", context_json="{}", db_path=db,
            suite_id="suite_old")
        assert quiz_engine.quiz_state_for_learner("L", "sorting", db_path=db, suite_id="suite_old")
        assert quiz_engine.quiz_state_for_learner("L", "sorting", db_path=db, suite_id="suite_new") is None
        # legacy (no suite) lookup still finds it
        assert quiz_engine.quiz_state_for_learner("L", "sorting", db_path=db)


# ---------------------------------------------------------------------------
# normalize_concept — legacy alias folding
# ---------------------------------------------------------------------------

class TestNormalizeConcept:
    @pytest.mark.parametrize("raw,expected", [
        ("arrays", "arrays_two_pointer"),
        ("ARRAYS", "arrays_two_pointer"),
        ("Array", "arrays_two_pointer"),
        ("two-pointer", "arrays_two_pointer"),
        ("Two Pointer", "arrays_two_pointer"),
        ("Recursion", "recursion"),
        ("SORTING", "sorting"),
        ("arrays/two-pointer", "arrays_two_pointer"),  # legacy spelling folds to canonical
        ("arrays_two_pointer", "arrays_two_pointer"),  # already canonical
    ])
    def test_known_inputs(self, raw, expected):
        from clm_store import normalize_concept
        assert normalize_concept(raw) == expected

    def test_unknown_passthrough(self):
        from clm_store import normalize_concept
        assert normalize_concept("quantum_magic") == "quantum_magic"

    def test_upsert_folds_alias_instead_of_crashing(self, tmp_path):
        from clm_store import init_db, upsert_learner_concept, get_learner_concept
        db = str(tmp_path / "alias.db")
        init_db(db)
        upsert_learner_concept(learner_id="alias_learner", concept="arrays", mastery=0.5,
                               misconceptions=[], severity="low", confidence=0.5, db_path=db)
        row = get_learner_concept("alias_learner", "arrays_two_pointer", db_path=db)
        assert row is not None  # stored under the canonical key, not the alias
