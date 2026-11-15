"""Metric 5 — Intervention Accuracy.

Part A (adaptation): seed eval learners with KNOWN severity into the eval DB,
then drive the production path server._template_session_result (the exact
function the /session endpoint calls) and compare the returned
adaptation_context against the frozen rubric.

Part B (quiz targeting): quiz_engine.resolve_target_misconception on frozen
(question_target, learner_scores) pairs.

Result = matched expectations / 12. Written to
eval/results/metric5_intervention.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import server  # noqa: E402
from clm_store import upsert_learner_concept  # noqa: E402
from quiz_engine import resolve_target_misconception  # noqa: E402
from fixtures_intervention import INTERVENTION_CASES  # noqa: E402

OUT = ROOT / "eval" / "results" / "metric5_intervention.json"
EVAL_DB = ROOT / "eval" / "eval_db.sqlite"


def main() -> int:
    rows = []
    correct = 0
    total = 0

    print(f"Part A: adaptation (seeding {len(INTERVENTION_CASES['adaptation'])} learners)")
    for case in INTERVENTION_CASES["adaptation"]:
        seed = case["seed"]
        upsert_learner_concept(
            learner_id=case["learner_id"],
            concept=case["concept"],
            mastery=seed["mastery"],
            misconceptions=seed["misconceptions"],
            severity=seed["severity"],
            confidence=seed["confidence"],
            misconception_scores=seed["misconception_scores"],
            db_path=str(EVAL_DB),
        )
        req = server.SessionRequest(learner_id=case["learner_id"], concept=case["concept"],
                                    problem=case["problem"])
        resp = server._template_session_result(req, str(EVAL_DB))
        got = resp.get("adaptation_context") or {}
        expected = case["expected_adaptation"]
        diffs = [k for k in expected if got.get(k) != expected[k]]
        ok = not diffs and bool(got)
        total += 1
        correct += ok
        rows.append({"id": case["id"], "kind": "adaptation", "expected": expected,
                     "got": got, "mismatches": diffs, "agreed": ok})
        print(f"  {'OK ' if ok else 'MISS'} {case['id']} expected_severity={expected['severity']} "
              f"got_severity={got.get('severity')} mismatches={diffs}")

    print(f"Part B: quiz targeting ({len(INTERVENTION_CASES['targeting'])} cases)")
    for case in INTERVENTION_CASES["targeting"]:
        got = resolve_target_misconception(case["question_target"], case["learner_scores"])
        ok = got == case["expected"]
        total += 1
        correct += ok
        rows.append({"id": case["id"], "kind": "targeting", "expected": case["expected"],
                     "got": got, "agreed": ok, "note": case["note"]})
        print(f"  {'OK ' if ok else 'MISS'} {case['id']} expected={case['expected']} got={got} ({case['note']})")

    result = {
        "metric": "Intervention Accuracy",
        "n_cases": total,
        "correct": correct,
        "result": f"{correct}/{total}",
        "rate": round(correct / total, 4) if total else 0.0,
        "rows": rows,
        "setup": ("Part A drives server._template_session_result (the production "
                  "/session path) against CLM rows seeded with known severity; "
                  "the rubric (mss_engine severity bands) was frozen from the "
                  "code BEFORE any run. Part B: quiz_engine."
                  "resolve_target_misconception."),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\n===== Metric 5: Intervention Accuracy =====")
    print(f"Result: {correct}/{total} = {correct / total:.1%}")
    print(f"Results -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
