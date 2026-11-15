"""Build a Playwright reproduction of the full renderer flow.

Creates `scratch/cognidsa-repro-viz.html` (real rendered viz fixture) and
`scratch/cognidsa-repro-index.html` (copy of index.html with an injected
`window.cogniDSA` stub) so the whole UI flow can be driven offline:

runSession -> viz-complete -> Take Test -> Run submission (concluded) ->
auto-trigger -> quiz-mode.

The stubbed responses mirror the exact payload shapes of server.py routes.
"""
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dsa_visualizer.tracer import trace_code
from dsa_visualizer.nodes import build_visualization
from dsa_visualizer.explainer import explain_steps

# ---------------------------------------------------------------- viz fixture
code = """
class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = next

def make_list(values):
    dummy = ListNode(0)
    current = dummy
    for v in values:
        current.next = ListNode(v)
        current = current.next
    return dummy.next

def solve(values):
    node = make_list(values)
    total = 0
    while node:
        total += node.val
        node = node.next
    return total

values = [2, 4, 3]
result = solve(values)
print(result)
"""
trace = trace_code(code)
explained = explain_steps(trace, code, "Sum a linked list of values", use_llm=False)
state = {"problem": "Sum a linked list of values.", "code": code, "trace": explained}
html = build_visualization(state)
html = html.replace("__ADAPTATION_CONTEXT_JSON__", "null")

viz_out = ROOT / "scratch" / "cognidsa-repro-viz.html"
viz_out.write_text(html, encoding="utf-8")
print("viz fixture:", viz_out, f"steps={len(explained.get('steps', []))}")

# ------------------------------------------------------------- stub injection
STUB = """<script>
(function () {
  "use strict";
  const responses = {
    quizState: { status: "absent", quiz_id: null },
    evaluateTestSubmission: {
      status: "scored", all_passed: true, attempts_used: 1, max_attempts: 3,
      misconception_id: "STUB-01", misconception_delta: -20,
      score_updated: true, rationale: "stub verdict", results: [
        { index: 0, name: "Example 1", passed: true },
        { index: 1, name: "Example 2", passed: true },
      ],
      clm_state: null,
    },
    startTestSession: {
      suite_id: "suite_stub", title: "Stub test", problem: "Sum the values linked in `values`.",
      entry_function: "solve", starter_code: "def solve(values):\\n    # TODO\\n",
      cases: [], attempts_used: 0, max_attempts: 3, offline: false,
    },
    generateQuiz: {
      quiz_id: "quiz_stub", status: "ready", problem: "Sum a linked list of values.",
      questions: [
        { q_type: "mcq", text: "Stub MCQ?", options: ["a", "b", "c", "d"], answer: "a" },
        { q_type: "msq", text: "Stub MSQ?", options: ["p", "q", "r"], answer: "p" },
        { q_type: "interview", text: "Stub interview?", answer: "key points" },
      ],
    },
  };
  window.REPRO = {
    calls: [],
    responses: responses,
  };
  const calls = window.REPRO.calls;
  const wrap = (name, fn) => async (...args) => { calls.push([name, args]); return fn(...args); };
  const ok = (body) => Promise.resolve(JSON.parse(JSON.stringify(body)));
  window.cogniDSA = {
    getLearners: wrap("getLearners", () => ok({ learners: ["stub_learner"] })),
    getLearnerConcepts: wrap("getLearnerConcepts", () => ok({ concepts: [] })),
    createLearner: wrap("createLearner", () => ok({ status: "created" })),
    runSession: wrap("runSession", () => ok({
      rejected: false, rejection_reason: "",
      output_path: "http://127.0.0.1:8902/scratch/cognidsa-repro-viz.html",
      code: "print('stub')", adaptation_context: {},
    })),
    startTestSession: wrap("startTestSession", () => ok(responses.startTestSession)),
    evaluateTestSubmission: wrap("evaluateTestSubmission", () => ok(responses.evaluateTestSubmission)),
    generateQuiz: wrap("generateQuiz", () => ok(responses.generateQuiz)),
    getQuizState: wrap("getQuizState", () => ok(responses.quizState)),
    submitQuiz: wrap("submitQuiz", () => ok({
      status: "submitted", score_applied: true, score: 22, max_score: 30, clm_state: null,
    })),
    quizState: wrap("quizState", () => ok({ status: "absent", quiz_id: null })),
    logChatEvidence: wrap("logChatEvidence", () => ok({ status: "logged" })),
    logHesitationEvidence: wrap("logHesitationEvidence", () => ok({ status: "logged" })),
  };
})();
</script>"""

index_path = ROOT / "index.html"
page = index_path.read_text(encoding="utf-8")
assert "__COGNIDSA_REPRO_STUB__" not in page

if not re.search(r"<base\s", page, re.IGNORECASE):
    page = page.replace("<head>", "<head>\n  <base href=\"/\">", 1)
page = page.replace("<head>", "<head>\n  __COGNIDSA_REPRO_STUB__", 1)
page = page.replace("__COGNIDSA_REPRO_STUB__", STUB, 1)

repro_out = ROOT / "scratch" / "cognidsa-repro-index.html"
repro_out.write_text(page, encoding="utf-8")
print("repro index:", repro_out)
