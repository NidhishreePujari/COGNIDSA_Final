"""Unit tests for the DSA guardrail gate (pipeline node 0).

The guardrail is LLM-backed: it walks the canonical provider/model chain and
asks the model whether the input is a DSA problem. These tests stub the LLM
clients (no network) and lock in the contract:

- DSA problems are allowed, off-topic inputs are rejected
- unusable replies rotate to the next chain candidate
- only when every reachable model replied unusably does the gate fail OPEN
- when NO model is reachable the gate raises LLMUnavailableError (honest
  "LLM is off" failure — never silently passes)
- rate-limited models are parked and skipped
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


DSA_INPUTS = [
    "Given nums = [3,1,2], sort in-place. Output: [1,2,3]",
    "Write a recursive function to compute factorial of N.",
    "Input: nums = [2,0,2,1,1,0]\nOutput: [0,0,1,1,2,2]",
    "Given a binary tree, return its inorder traversal.",
    "Implement a stack using two queues.",
    "Find the two numbers in nums that add up to target.",
]

NON_DSA_INPUTS = [
    "What is the weather today?",
    "Build me a React web app.",
    "Write me a poem about the ocean.",
    "What is the capital of France?",
    "Explain photosynthesis in plants.",
]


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
    """Stub llm.get_llm so each chain target yields the scripted verdict.

    ``verdicts`` maps model name -> FakeLLM. Returns the list of
    (provider, model) constructions for assertions.
    """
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
    # is_model_cooled/note_rate_limit stay REAL: cooldown parking is shared
    # llm._model_cooldown state, cleared in setup/teardown_method.
    return created


class TestClassifyIsDsa:
    def setup_method(self):
        llm._model_cooldown.clear()

    def teardown_method(self):
        llm._model_cooldown.clear()

    @pytest.mark.parametrize("problem", DSA_INPUTS)
    def test_dsa_inputs_pass(self, monkeypatch, problem):
        verdict = json.dumps({"is_dsa": True, "reason": "algorithm task"})
        _patch_chain(monkeypatch, {"openai/gpt-oss-120b": FakeLLM(content=verdict)})
        assert guardrail.classify_is_dsa(problem) is True

    @pytest.mark.parametrize("problem", NON_DSA_INPUTS)
    def test_non_dsa_inputs_rejected(self, monkeypatch, problem):
        verdict = json.dumps({"is_dsa": False, "reason": "not an algorithm task"})
        _patch_chain(monkeypatch, {"openai/gpt-oss-120b": FakeLLM(content=verdict)})
        assert guardrail.classify_is_dsa(problem) is False

    def test_unusable_reply_rotates_to_next_candidate(self, monkeypatch):
        created = _patch_chain(monkeypatch, {
            "openai/gpt-oss-120b": FakeLLM(content="I think yes."),   # no JSON
            "nvidia/nemotron-3.5-lightning:free":
                FakeLLM(content=json.dumps({"is_dsa": False})),
        })
        assert guardrail.classify_is_dsa("Build me a website") is False
        assert created[0] == ("groq", "openai/gpt-oss-120b")
        assert created[1][0] == "openrouter"  # correct endpoint for the slug

    def test_all_unusable_fails_open(self, monkeypatch):
        _patch_chain(monkeypatch, {
            "openai/gpt-oss-120b": FakeLLM(content="garbage"),
            "nvidia/nemotron-3.5-lightning:free": FakeLLM(content="also garbage"),
        })
        assert guardrail.classify_is_dsa("sort an array") is True

    def test_unreachable_chain_raises_llm_off(self, monkeypatch):
        _patch_chain(monkeypatch, {
            "openai/gpt-oss-120b": FakeLLM(exc=RuntimeError("connection refused")),
            "nvidia/nemotron-3.5-lightning:free": FakeLLM(exc=RuntimeError("connection refused")),
        })
        with pytest.raises(llm.LLMUnavailableError) as ei:
            guardrail.classify_is_dsa("sort an array")
        assert "LLM is off" in str(ei.value)

    def test_429_parks_model_and_rotates(self, monkeypatch):
        _patch_chain(monkeypatch, {
            "openai/gpt-oss-120b": FakeLLM(exc=RuntimeError("Error code: 429 - rate limit")),
            "nvidia/nemotron-3.5-lightning:free":
                FakeLLM(content=json.dumps({"is_dsa": True})),
        })
        assert guardrail.classify_is_dsa("factorial of n") is True
        assert llm.is_model_cooled("groq", "openai/gpt-oss-120b")

    def test_cooled_model_is_skipped(self, monkeypatch):
        llm.note_rate_limit("groq", "openai/gpt-oss-120b", RuntimeError("Error code: 429"))
        created = _patch_chain(monkeypatch, {
            "nvidia/nemotron-3.5-lightning:free":
                FakeLLM(content=json.dumps({"is_dsa": True})),
        })
        assert guardrail.classify_is_dsa("factorial of n") is True
        assert all(c[1] != "openai/gpt-oss-120b" for c in created)

    def test_fenced_json_is_parsed(self, monkeypatch):
        fenced = '```json\n{"is_dsa": false, "reason": "poem"}\n```'
        _patch_chain(monkeypatch, {"openai/gpt-oss-120b": FakeLLM(content=fenced)})
        assert guardrail.classify_is_dsa("a poem about the ocean") is False

    def test_empty_problem_rejected(self, monkeypatch):
        # No LLM call needed; empty input is always rejected.
        _patch_chain(monkeypatch, {})
        assert guardrail.classify_is_dsa("") is False
        assert guardrail.classify_is_dsa("   ") is False


class TestGuardrailNode:
    def test_node_rejects_with_shared_reason(self, monkeypatch):
        from dsa_visualizer.nodes import guardrail_node
        monkeypatch.setattr(
            "dsa_visualizer.nodes.classify_request",
            lambda p, c=None: {"is_dsa": False, "best_concept": None, "match": True, "reason": ""},
        )
        out = guardrail_node({"problem": "What is the weather today?"})
        assert out["rejected"] is True
        assert "Only DSA problems are allowed" in out["rejection_reason"]

    def test_node_allows_dsa(self, monkeypatch):
        from dsa_visualizer.nodes import guardrail_node
        monkeypatch.setattr(
            "dsa_visualizer.nodes.classify_request",
            lambda p, c=None: {"is_dsa": True, "best_concept": None, "match": True, "reason": ""},
        )
        out = guardrail_node({"problem": "sort an array of 0s 1s 2s"})
        assert out["rejected"] is False

    def test_node_rejects_empty_problem_without_llm(self, monkeypatch):
        from dsa_visualizer.nodes import guardrail_node
        out = guardrail_node({"problem": "   "})
        assert out["rejected"] is True
