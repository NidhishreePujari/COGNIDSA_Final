"""Build a REAL-BACKEND end-to-end fixture.

`scratch/cognidsa-e2e-index.html` = index.html with a `window.cogniDSA` stub
that forwards every call to the real FastAPI server on 127.0.0.1:8765 (the
same server the Electron app spawns). The viz output file is served from the
`output/` directory via a second http.server (port 8903).

Usage:
  1. .venv\\Scripts\\python.exe -m uvicorn server:app --port 8765
     (with COGNIDSA_SESSION_TEMPLATE=1 for a deterministic viz seam)
  2. python -m http.server 8902 -d .   (this fixture)
  3. python -m http.server 8903 -d output
  4. Playwright -> http://127.0.0.1:8902/scratch/cognidsa-e2e-index.html
"""
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

STUB = """<script>
(function () {
  "use strict";
  // Real-backend bridge: same routes as main.js makeHttpRequest.
  const SERVER = "http://127.0.0.1:8766";
  window.E2E = { calls: [], server: SERVER };
  const calls = window.E2E.calls;
  async function http(path, method, body) {
    calls.push([method + " " + path]);
    const res = await fetch(SERVER + path, {
      method: method || "GET",
      headers: { "Content-Type": "application/json" },
      body: body === undefined || body === null ? undefined : JSON.stringify(body),
    });
    let data = {};
    try { data = await res.json(); } catch (e) {}
    if (!res.ok) throw new Error(data.detail || ("HTTP " + res.status));
    return data;
  }
  window.cogniDSA = {
    runSession: (learnerId, concept, problem) =>
      http("/session", "POST", { learner_id: learnerId, concept: concept, problem: problem })
        .then(r => ({
          ...r,
          // output_path is a disk path; serve the rendered HTML same-origin
          // (project root is served on 8902, output/ lives under it).
          output_path: "http://127.0.0.1:8902/output/" + String(r.output_path || "").split(/[\\\\/]/).pop(),
        })),
    getLearners: () => http("/learners"),
    createLearner: (learnerId) => http("/learners", "POST", { learner_id: learnerId }),
    getLearnerConcepts: (learnerId) => http("/learners/" + encodeURIComponent(learnerId) + "/concepts"),
    logChatEvidence: (payload) => http("/evidence/chat", "POST", payload),
    logHesitationEvidence: (payload) => http("/evidence/hesitation", "POST", payload),
    askTutor: (payload) => http("/chat/ask", "POST", payload),
    startTestSession: (learnerId, concept, problem) =>
      http("/test/start", "POST", { learner_id: learnerId, concept: concept, problem: problem }),
    evaluateTestSubmission: (payload) => http("/test/evaluate", "POST", payload),
    generateQuiz: (payload) => http("/quiz/generate", "POST", payload),
    submitQuiz: (payload) => http("/quiz/submit", "POST", payload),
    getQuizState: (learnerId, concept, suiteId) =>
      http("/quiz/state?learner_id=" + encodeURIComponent(learnerId) + "&concept=" + encodeURIComponent(concept) + "&suite_id=" + encodeURIComponent(suiteId || "")),
  };
})();
</script>"""

index_path = ROOT / "index.html"
page = index_path.read_text(encoding="utf-8")

if not re.search(r"<base\s", page, re.IGNORECASE):
    page = page.replace("<head>", '<head>\n  <base href="/">', 1)
page = page.replace("<head>", "<head>\n" + STUB, 1)

out = ROOT / "scratch" / "cognidsa-e2e-index.html"
out.write_text(page, encoding="utf-8")
print("e2e index:", out)
