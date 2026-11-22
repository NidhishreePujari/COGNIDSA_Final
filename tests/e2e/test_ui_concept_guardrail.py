"""Live UI walkthrough of the guardrail (opt-in).

Skipped by default because it drives a real browser and the real LLM:

    $env:COGNIDSA_E2E = "1"
    python -m pytest tests/e2e -q

The test reuses a backend already listening on 127.0.0.1:8765 (or starts one)
and serves ``index.html`` on 127.0.0.1:8792. It injects the same
``window.cogniDSA`` shim the Electron preload provides, so the page talks to
the live backend from a plain browser.

Cases:
  1. sorting problem + Recursion selected  -> reject, names Sorting;
  2. sorting problem + Sorting selected    -> "Trace ready.";
  3. BFS graph problem + Sorting selected  -> "concept ... not available".
"""

import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BACKEND = "http://127.0.0.1:8765"
UI_PORT = 8792

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(
        os.environ.get("COGNIDSA_E2E") != "1",
        reason="set COGNIDSA_E2E=1 to run the live UI walkthrough (needs LLM keys)",
    ),
]

SHIM = """
(() => {
  const API = "http://127.0.0.1:8765";
  const post = (path, body) =>
    fetch(API + path, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body),
    }).then(r => r.json());
  const get = (path) => fetch(API + path).then(r => r.json());
  window.cogniDSA = {
    runSession: (learnerId, concept, problem) =>
      post("/session", {learner_id: learnerId || null, concept: concept || null, problem}),
    getLearners: () => get("/learners"),
    createLearner: (id) => post("/learners", {learner_id: id}),
    getLearnerConcepts: (id) => get("/learners/" + encodeURIComponent(id) + "/concepts"),
    logChatEvidence: (p) => post("/evidence/chat", p),
    logHesitationEvidence: (p) => post("/evidence/hesitation", p),
    askTutor: (p) => post("/chat/ask", p),
    startTestSession: (l, c, p) => post("/test/start", {learner_id: l, concept: c, problem: p}),
    evaluateTestSubmission: (p) => post("/test/evaluate", p),
    generateQuiz: (p) => post("/quiz/generate", p),
    submitQuiz: (p) => post("/quiz/submit", p),
    getQuizState: (l, c, s) =>
      get(`/quiz/state?learner_id=${encodeURIComponent(l||"")}&concept=${encodeURIComponent(c||"")}&suite_id=${encodeURIComponent(s||"")}`),
  };
})();
"""


def _health_ok() -> bool:
    try:
        with urllib.request.urlopen(f"{BACKEND}/health", timeout=2) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError):
        return False


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


@pytest.fixture(scope="module")
def backend():
    if _health_ok():
        yield BACKEND
        return

    env = dict(os.environ)
    env.setdefault("COGNIDSA_NO_BROWSER", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    process = subprocess.Popen(
        [sys.executable, "server.py"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.time() + 40
        while time.time() < deadline:
            if _health_ok():
                break
            time.sleep(0.5)
        else:
            pytest.skip("backend did not become healthy; start `python server.py` manually")
        yield BACKEND
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()


@pytest.fixture(scope="module")
def ui_server():
    if not _port_free(UI_PORT):
        pytest.skip(f"port {UI_PORT} is already in use")
    handler = lambda *args, **kwargs: SimpleHTTPRequestHandler(  # noqa: E731
        *args, directory=str(ROOT), **kwargs
    )
    httpd = ThreadingHTTPServer(("127.0.0.1", UI_PORT), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{UI_PORT}"
    finally:
        httpd.shutdown()
        httpd.server_close()


def _wait_for_status(page, before: str, deadline_s: float = 120) -> str:
    deadline = time.time() + deadline_s
    text = ""
    while time.time() < deadline:
        text = page.inner_text("#statusBox")
        if text.strip() and text != before and "Tracing" not in text:
            return text
        time.sleep(0.5)
    return text


def _run_case(page, problem, concept, expect_contains=None, expect_ready=False):
    page.fill("#problemInput", problem)
    page.select_option("#conceptSelect", concept)
    before = page.inner_text("#statusBox")
    page.click("#btnRun")
    text = _wait_for_status(page, before)

    if expect_contains:
        assert expect_contains.lower() in text.lower(), text
    if expect_ready:
        assert "Trace ready" in text, text

    # Reset for the next case; a successful trace switches to workspace mode.
    page.evaluate(
        "document.getElementById('statusBox').textContent = "
        "'Ready. Choose a concept and paste a problem to begin.'"
    )
    if not page.is_visible("#problemInput"):
        page.evaluate("typeof leaveWorkspace === 'function' && leaveWorkspace()")
        page.wait_for_selector("#problemInput", state="visible", timeout=15000)


def test_guardrail_walkthrough(backend, ui_server):
    playwright_api = pytest.importorskip("playwright.sync_api")
    with playwright_api.sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 950})
            page.add_init_script(SHIM)
            page.goto(f"{ui_server}/index.html")
            page.wait_for_selector("#btnRun", timeout=30000)

            _run_case(
                page,
                "Sort this array in place: [3,1,2] -> [1,2,3] using bubble sort.",
                "recursion",
                expect_contains="please select Sorting",
            )
            _run_case(
                page,
                "Sort this array in place: [3,1,2] -> [1,2,3] using bubble sort.",
                "sorting",
                expect_ready=True,
            )
            _run_case(
                page,
                "Find the shortest path between two cells in a grid using BFS.",
                "sorting",
                expect_contains="not available in our system right now",
            )
        finally:
            browser.close()
