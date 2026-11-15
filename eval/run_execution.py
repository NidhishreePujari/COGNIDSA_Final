"""Metric 9 — Execution Correctness.

Runs every frozen case through the production runner
(test_engine.evaluate_submission — the exact call /test/evaluate makes) and
checks the runner's verdict against the hand-verified frozen verdict:

  correct -> every case passes AND actual == expected on every case
  buggy   -> at least one case fails (runner flags the code as failing)

Result = agreements / 28. Written to eval/results/metric9_execution.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from test_engine import evaluate_submission  # noqa: E402
from fixtures_execution import CASES  # noqa: E402

OUT = ROOT / "eval" / "results" / "metric9_execution.json"


def main() -> int:
    print(f"Running {len(CASES)} frozen functions through evaluate_submission...")
    rows = []
    for case in CASES:
        suite = {"entry_function": case["entry_function"],
                 "cases": [{"name": n, "input": i, "expected": e, "hidden": False}
                           for (n, i, e) in case["cases"]]}
        results = evaluate_submission(case["code"], suite)
        if case["kind"] == "correct":
            agreed = all(r["passed"] and r.get("actual") == exp
                         for r, (_, _, exp) in zip(results, case["cases"]))
        else:  # buggy: runner must flag at least one failure
            agreed = any(not r["passed"] for r in results)
        rows.append({
            "id": case["id"], "kind": case["kind"],
            "expected_verdict": case["kind"],
            "runner_agreed": agreed,
            "note": case["note"],
            "case_results": [
                {"name": c["name"] if isinstance(c, dict) else n,
                 "passed": r["passed"], "actual": r.get("actual")}
                for r, c in zip(results, [{"name": n} for (n, _, _) in case["cases"]])
            ],
        })
        mark = "OK " if agreed else "MISS"
        print(f"  {mark} {case['id']} ({case['kind']}) {case['note']}")

    correct_n = sum(1 for r in rows if r["runner_agreed"])
    result = {
        "metric": "Execution Correctness",
        "n_cases": len(rows),
        "correct": correct_n,
        "result": f"{correct_n}/{len(rows)}",
        "rate": round(correct_n / len(rows), 4),
        "rows": rows,
        "setup": ("Runner = test_engine.evaluate_submission (production path used "
                  "by /test/evaluate), with the frozen CASE_TIME_LIMIT_S guard "
                  "active. Verdicts hand-verified before any run."),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\n===== Metric 9: Execution Correctness =====")
    print(f"Result: {correct_n}/{len(rows)} = {correct_n / len(rows):.1%}")
    print(f"Results -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
