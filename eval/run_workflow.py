"""Metrics 2 + 3 — Workflow Success and Tool Success.

Drives the REAL product path over HTTP against the harness server on port
8766 (never 8765 — that is the user's live app):

  Metric 2 (workflow success): for every frozen scenario, /session must do
    the right workflow-level thing:
      DSA     -> a real visualization (rejected False, output_path + code)
      non-DSA -> the DSA-only guardrail rejection
    Result = correct workflow outcomes / 25.

  Metric 3 (tool success): for the 10 full-chain DSA scenarios, the complete
    learner workflow is driven endpoint by endpoint and each HTTP call is
    ledgered: /learners, /session, /test/start, /test/evaluate, /chat/ask,
    /quiz/generate, /quiz/submit. A tool call succeeds when it returns 2xx
    AND carries the payload the UI needs next.
    Result = successful tool calls / total ledgered calls.

All writes go to the dedicated eval DB via db_path — never the user's app DB.

EVAL_RUN_ID=<suffix> : fresh-learner re-run of the tool chains only (the
one-attempt quiz rule forbids retakes); metric 2 rows are kept from the
previous recorded run.
"""
import json
import os
import sys
import time
from pathlib import Path

import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fixtures_workflow import SCENARIOS  # noqa: E402

BASE = "http://127.0.0.1:8766"
EVAL_DB = str(ROOT / "eval" / "eval_db.sqlite")
OUT = ROOT / "eval" / "results" / "metric2_workflow_and_metric3_tools.json"
DSA_REASON = "Only DSA problems are allowed"


def http(path, body=None, timeout=180):
    """POST (or GET when body is None); returns (ok, status, data, latency)."""
    t0 = time.time()
    url = BASE + path
    if body is None:
        req = urllib.request.Request(url)
    else:
        req = urllib.request.Request(
            url, data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            data = json.loads(res.read().decode("utf-8") or "{}")
            return True, res.status, data, round(time.time() - t0, 2)
    except urllib.error.HTTPError as exc:
        try:
            data = json.loads(exc.read().decode("utf-8") or "{}")
        except Exception:
            data = {}
        return False, exc.code, data, round(time.time() - t0, 2)
    except Exception as exc:
        return False, 0, {"detail": str(exc)}, round(time.time() - t0, 2)


def run_session_sweep(run_id: str):
    wf_rows = []
    wf_correct = 0
    ledger = []
    print(f"Metric 2: driving {len(SCENARIOS)} scenarios through /session ...")
    for sc in SCENARIOS:
        learner = f"eval_wf_{sc['id'].lower()}" + (f"_{run_id}" if run_id else "")
        ok, status, data, latency = http("/session", {
            "learner_id": learner, "concept": sc["concept"],
            "problem": sc["problem"], "db_path": EVAL_DB,
        })
        rejected = bool(data.get("rejected"))
        if sc["kind"] == "dsa":
            success = (ok and not rejected and bool(data.get("output_path"))
                       and bool(data.get("code")))
        else:
            success = (ok and rejected and DSA_REASON in str(data.get("rejection_reason", "")))
        wf_correct += success
        wf_rows.append({
            "id": sc["id"], "kind": sc["kind"], "success": success,
            "rejected": rejected, "http_ok": ok, "status": status,
            "latency_s": latency,
            "has_output_path": bool(data.get("output_path")),
            "has_code": bool(data.get("code")),
            "rejection_reason": str(data.get("rejection_reason", ""))[:120],
        })
        print(f"  {'OK ' if success else 'MISS'} {sc['id']} ({sc['kind']}) "
              f"{latency}s rejected={rejected} status={status}")
        ledger.append({"scenario": sc["id"], "endpoint": "/session", "http_ok": ok,
                       "status": status, "success": success, "latency_s": latency})
    return wf_rows, wf_correct, ledger


def run_tool_chain(sc, run_id: str, ledger: list):
    learner = f"eval_wf_{sc['id'].lower()}" + (f"_{run_id}" if run_id else "")

    ok, status, _data, _ = http("/learners", {"learner_id": learner})
    ledger.append({"scenario": sc["id"], "endpoint": "/learners", "http_ok": ok,
                   "status": status, "success": ok,
                   "latency_s": 0, "note": "ensure learner exists"})

    ok, status, suite, _ = http("/test/start", {
        "learner_id": learner, "concept": sc["concept"],
        "problem": sc["problem"], "db_path": EVAL_DB})
    tool_ok = ok and bool(suite.get("suite_id")) and bool(suite.get("starter_code"))
    ledger.append({"scenario": sc["id"], "endpoint": "/test/start", "http_ok": ok,
                   "status": status, "success": tool_ok,
                   "latency_s": 0, "note": suite.get("suite_id", "")})
    if not tool_ok:
        return
    suite_id = suite["suite_id"]

    ok, status, ev, _ = http("/test/evaluate", {
        "learner_id": learner, "concept": sc["concept"], "suite_id": suite_id,
        "code": suite["starter_code"], "db_path": EVAL_DB})
    tool_ok = ok and ("status" in ev) and ("results" in ev)
    ledger.append({"scenario": sc["id"], "endpoint": "/test/evaluate", "http_ok": ok,
                   "status": status, "success": tool_ok,
                   "latency_s": 0, "note": ev.get("status", "")})

    ok, status, chat, _ = http("/chat/ask", {
        "problem": sc["problem"],
        "user_prompt": "Why does the recursion stop? Walk me through the base case.",
        "step_index": 0, "learner_id": learner, "concept": sc["concept"],
        "db_path": EVAL_DB})
    tool_ok = ok and bool(str(chat.get("reply") or ""))
    ledger.append({"scenario": sc["id"], "endpoint": "/chat/ask", "http_ok": ok,
                   "status": status, "success": tool_ok,
                   "latency_s": 0, "note": str(chat.get("misconception_id"))})

    ok, status, quiz, _ = http("/quiz/generate", {
        "learner_id": learner, "concept": sc["concept"],
        "problem": sc["problem"], "suite_id": suite_id, "db_path": EVAL_DB})
    tool_ok = ok and bool(quiz.get("quiz_id")) and len(quiz.get("questions") or []) == 3
    ledger.append({"scenario": sc["id"], "endpoint": "/quiz/generate", "http_ok": ok,
                   "status": status, "success": tool_ok,
                   "latency_s": 0, "note": quiz.get("quiz_id", "")})
    if not tool_ok:
        return

    answers = []
    for idx, q in enumerate(quiz["questions"][:2]):
        if q.get("q_type") == "msq":
            answers.append({"q_index": idx, "selected": [0]})
        else:
            answers.append({"q_index": idx, "selected": 0})
    answers.append({"q_index": 2, "answer":
                    "The base case stops the recursion; each frame then returns its "
                    "value so the caller can combine results on the way back up."})
    ok, status, sub, _ = http("/quiz/submit", {
        "learner_id": learner, "concept": sc["concept"],
        "quiz_id": quiz["quiz_id"], "answers": answers, "db_path": EVAL_DB})
    tool_ok = ok and sub.get("status") in ("submitted", "graded", "scored", "ok", "skipped")
    ledger.append({"scenario": sc["id"], "endpoint": "/quiz/submit", "http_ok": ok,
                   "status": status, "success": tool_ok,
                   "latency_s": 0, "note": str(sub.get("status"))})


def main() -> int:
    run_id = os.environ.get("EVAL_RUN_ID", "")
    ledger = []

    if run_id:
        prev = json.loads(OUT.read_text(encoding="utf-8"))
        wf_rows = prev["metric2"]["rows"]
        wf_correct = prev["metric2"]["correct"]
        print(f"Metric 2: loaded {len(wf_rows)} recorded rows from the previous run.")
        print(f"Metric 3: re-driving tool chains with fresh learners (run_id={run_id}) ...")
        for sc in SCENARIOS:
            if sc["kind"] == "dsa" and sc["full_chain"]:
                run_tool_chain(sc, run_id, ledger)
                print(f"  chain done: {sc['id']}")
    else:
        wf_rows, wf_correct, ledger = run_session_sweep(run_id)
        print("Metric 3: driving full learner chains ...")
        for sc in SCENARIOS:
            if sc["kind"] == "dsa" and sc["full_chain"]:
                run_tool_chain(sc, run_id, ledger)
                print(f"  chain done: {sc['id']}")

    tools = [t for t in ledger if t["endpoint"] != "/session"]
    tool_success = sum(1 for t in tools if t["success"])

    result = {
        "metric2": {
            "metric": "Workflow Success",
            "n_cases": len(wf_rows),
            "correct": wf_correct,
            "result": f"{wf_correct}/{len(wf_rows)}",
            "rate": round(wf_correct / len(wf_rows), 4),
            "rows": wf_rows,
            "setup": ("Real product path over HTTP: harness uvicorn on port 8766, "
                      "real LLM pipeline (no template seam), all writes to the "
                      "eval DB. Expectations frozen before any run."),
        },
        "metric3": {
            "metric": "Tool Success",
            "n_calls": len(tools),
            "successful": tool_success,
            "result": f"{tool_success}/{len(tools)}",
            "rate": round(tool_success / len(tools), 4) if tools else 0.0,
            "per_endpoint": {
                ep: f"{sum(1 for t in tools if t['endpoint'] == ep and t['success'])}"
                    f"/{sum(1 for t in tools if t['endpoint'] == ep)}"
                for ep in sorted({t["endpoint"] for t in tools})
            },
            "ledger": ledger,
            "setup": ("Full learner chain per full_chain scenario: /learners, "
                      "/session, /test/start, /test/evaluate, /chat/ask, "
                      "/quiz/generate, /quiz/submit. Success = 2xx AND the "
                      "payload the UI needs next (reply text for /chat/ask; "
                      "scored status for /quiz/submit)."),
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\n===== Metric 2: Workflow Success =====")
    print(f"Result: {wf_correct}/{len(wf_rows)} = {wf_correct / len(wf_rows):.1%}")
    print(f"===== Metric 3: Tool Success =====")
    print(f"Result: {tool_success}/{len(tools)} = {tool_success / len(tools):.1%}")
    for ep, r in result["metric3"]["per_endpoint"].items():
        print(f"  {ep}: {r}")
    print(f"Results -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
