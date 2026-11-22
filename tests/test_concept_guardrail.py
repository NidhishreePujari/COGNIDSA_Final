"""Unit tests for the concept-match guardrail (gate 2, runs AFTER the DSA gate).

Contract:
- classify_concept_match parses {match, best_concept, reason} verdicts
- unusable replies rotate the chain; all-unusable fails OPEN (match=True)
- no reachable model raises LLMUnavailableError (honest "LLM is off")
- guardrail_node rejects a mismatch with a message naming the RIGHT concept
- guardrail_node rejects a problem whose concept is not shipped at all
- guardrail_node still allows a matching problem / skips gate 2 with no concept
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import dsa_visualizer.guardrail as guardrail
import dsa_visualizer.llm as llm


class FakeResponse:
    def __init__(self, content):
        self.content = content


class FakeLLM:
    def __init__(self, content=None, exc=None):
        self.content = content
        self.exc = exc

    def invoke(self, messages):
        if self.exc is not None:
            raise self.exc
        return FakeResponse(self.content)


def _patch_chain(monkeypatch, verdicts):
    created = []

    def fake_get_llm(temperature=0.2, max_tokens=7000, model=None, timeout=None,
                     provider=None, model_kwargs=None):
        created.append((provider, model))
        return verdicts[model]

    monkeypatch.setattr(guardrail, "build_llm_targets", lambda: [
        ("groq", "openai/gpt-oss-120b", {}),
        ("openrouter", "nvidia/nemotron-3.5-lightning:free", {}),
    ])
    monkeypatch.setattr(guardrail, "get_llm", fake_get_llm)
    return created


MATCH = json.dumps({"match": True, "best_concept": "sorting", "reason": "ok"})
MISMATCH_TO_SORTING = json.dumps(
    {"match": False, "best_concept": "sorting", "reason": "needs sorting"}
)
UNSUPPORTED = json.dumps(
    {"match": False, "best_concept": "graphs", "reason": "graph problem"}
)


class TestClassifyConceptMatch:
    def setup_method(self):
        llm._model_cooldown.clear()

    def teardown_method(self):
        llm._model_cooldown.clear()

    def test_matching_problem_passes(self, monkeypatch):
        _patch_chain(monkeypatch, {"openai/gpt-oss-120b": FakeLLM(content=MATCH)})
        v = guardrail.classify_concept_match("sort the array [3,1,2]", "sorting")
        assert v["match"] is True
        assert v["best_concept"] == "sorting"

    def test_mismatch_reported_with_best_concept(self, monkeypatch):
        _patch_chain(monkeypatch, {"openai/gpt-oss-120b": FakeLLM(content=MISMATCH_TO_SORTING)})
        v = guardrail.classify_concept_match("sort the array [3,1,2]", "recursion")
        assert v["match"] is False
        assert v["best_concept"] == "sorting"

    def test_unsupported_concept_reported(self, monkeypatch):
        _patch_chain(monkeypatch, {"openai/gpt-oss-120b": FakeLLM(content=UNSUPPORTED)})
        v = guardrail.classify_concept_match("BFS shortest path in a grid", "sorting")
        assert v["match"] is False
        assert v["best_concept"] == "graphs"

    def test_unusable_reply_rotates_then_fails_open(self, monkeypatch):
        _patch_chain(monkeypatch, {
            "openai/gpt-oss-120b": FakeLLM(content="not json"),
            "nvidia/nemotron-3.5-lightning:free": FakeLLM(content="still not json"),
        })
        v = guardrail.classify_concept_match("sort an array", "sorting")
        assert v["match"] is True  # fail OPEN — never block on a formatting hiccup

    def test_unreachable_chain_raises_llm_off(self, monkeypatch):
        _patch_chain(monkeypatch, {
            "openai/gpt-oss-120b": FakeLLM(exc=RuntimeError("connection refused")),
            "nvidia/nemotron-3.5-lightning:free": FakeLLM(exc=RuntimeError("connection refused")),
        })
        with pytest.raises(llm.LLMUnavailableError):
            guardrail.classify_concept_match("sort an array", "sorting")

    def test_empty_problem_or_concept_passes_without_llm(self, monkeypatch):
        created = _patch_chain(monkeypatch, {})
        assert guardrail.classify_concept_match("", "sorting")["match"] is True
        assert guardrail.classify_concept_match("sort it", "")["match"] is True
        assert created == []  # no model was ever constructed


class TestConceptRejectionReason:
    def test_mismatch_names_the_right_concept(self):
        reason = guardrail.concept_rejection_reason("recursion", "sorting")
        assert "Sorting" in reason
        assert "Recursion" in reason
        assert "please select Sorting" in reason

    def test_unsupported_concept_says_unavailable(self):
        reason = guardrail.concept_rejection_reason("sorting", "graphs")
        assert "not available" in reason
        assert "Supported concepts:" in reason
        assert "Recursion" in reason and "Sorting" in reason and "Arrays / Two-pointer" in reason

    def test_alias_concept_normalized(self):
        # slash/alias forms of the arrays concept fold onto the canonical key
        reason = guardrail.concept_rejection_reason("arrays/two-pointer", "sorting")
        assert "Sorting" in reason
        assert "Arrays / Two-pointer" in reason

    def test_contradictory_verdict_falls_back_to_rephrase_hint(self):
        reason = guardrail.concept_rejection_reason("sorting", "sorting")
        assert "could not confirm" in reason.lower()


class TestGuardrailNodeConceptGate:
    def _patch_dsa_ok(self, monkeypatch):
        import dsa_visualizer.nodes as nodes
        monkeypatch.setattr(nodes, "classify_is_dsa", lambda p: True)
        monkeypatch.setattr(
            nodes, "classify_concept_match",
            lambda p, c: {"match": False, "best_concept": "sorting", "reason": ""},
        )
        monkeypatch.setattr(
            nodes, "concept_rejection_reason", guardrail.concept_rejection_reason
        )
        return nodes

    def test_mismatch_rejected_with_right_concept_in_reason(self, monkeypatch):
        nodes = self._patch_dsa_ok(monkeypatch)
        out = nodes.guardrail_node(
            {"problem": "sort [3,1,2] in place", "concept": "recursion"}
        )
        assert out["rejected"] is True
        assert "Sorting" in out["rejection_reason"]

    def test_matching_concept_allowed(self, monkeypatch):
        import dsa_visualizer.nodes as nodes
        monkeypatch.setattr(nodes, "classify_is_dsa", lambda p: True)
        monkeypatch.setattr(
            nodes, "classify_concept_match",
            lambda p, c: {"match": True, "best_concept": None, "reason": ""},
        )
        out = nodes.guardrail_node({"problem": "sort [3,1,2]", "concept": "sorting"})
        assert out["rejected"] is False

    def test_gate2_skipped_when_no_concept_given(self, monkeypatch):
        import dsa_visualizer.nodes as nodes
        monkeypatch.setattr(nodes, "classify_is_dsa", lambda p: True)

        def boom(p, c):
            raise AssertionError("gate 2 must not run without a concept")

        monkeypatch.setattr(nodes, "classify_concept_match", boom)
        out = nodes.guardrail_node({"problem": "sort [3,1,2]"})
        assert out["rejected"] is False

    def test_dsa_gate_still_runs_first(self, monkeypatch):
        import dsa_visualizer.nodes as nodes
        monkeypatch.setattr(nodes, "classify_is_dsa", lambda p: False)

        def boom(p, c):
            raise AssertionError("gate 2 must not run when gate 1 rejects")

        monkeypatch.setattr(nodes, "classify_concept_match", boom)
        out = nodes.guardrail_node(
            {"problem": "What is the weather?", "concept": "sorting"}
        )
        assert out["rejected"] is True
        assert "Only DSA problems are allowed" in out["rejection_reason"]
