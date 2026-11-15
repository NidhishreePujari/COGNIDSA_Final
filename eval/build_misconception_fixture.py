"""Build the misconception fixture: run every labelled case through the REAL
runner (test_engine.evaluate_submission) and freeze the summary the detector
sees in production. Validations:
  - buggy cases must fail at least one case (else the label is meaningless)
  - NONE cases must pass everything
  - RecursionError / timeouts / errors are legitimate failure evidence

Output: eval/fixtures/misconception_cases.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from test_engine import evaluate_submission  # noqa: E402
from fixtures_misconception import CASES  # noqa: E402

OUT = ROOT / "eval" / "fixtures" / "misconception_cases.json"


def main() -> int:
    built = []
    problems = []
    for case in CASES:
        suite = {
            "title": case["id"],
            "problem": case["problem"],
            "entry_function": case["entry_function"],
            "cases": [dict(c) for c in case["cases"]],
        }
        results = evaluate_submission(case["code"], suite)
        passed = [r for r in results if r["passed"]]
        failed = [r for r in results if not r["passed"]]
        label = case["expected_misconception"]
        if label == "NONE" and failed:
            problems.append(f"{case['id']}: labelled NONE but {len(failed)} case(s) failed: "
                            + "; ".join(str(r.get('error') or 'wrong output') for r in failed))
        if label != "NONE" and not failed:
            problems.append(f"{case['id']}: labelled {label} but ALL cases passed — fix the snippet or cases")
        # Freeze the production-shaped summary the detector will see.
        client_failed = [
            {k: r.get(k) for k in ("index", "name", "visible", "passed", "input",
                                   "expected", "actual", "error")}
            for r in failed
        ]
        built.append({
            "id": case["id"],
            "concept": case["concept"],
            "expected_misconception": label,
            "problem": case["problem"],
            "entry_function": case["entry_function"],
            "code": case["code"],
            "signature": case["signature"],
            "runner_summary": {
                "all_passed": not failed,
                "passed_count": len(passed),
                "failed_count": len(failed),
                "failed_results": client_failed,
                "error_summary": "; ".join(
                    str(r.get("error", "")) for r in client_failed if r.get("error")
                )[:600],
            },
        })
        status = "PASS-all" if not failed else f"{len(failed)} failed"
        print(f"  {case['id']:12s} label={label:8s} runner: {status}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "description": ("Frozen ground truth for Metric 1. Labels fixed before runs; "
                        "runner summaries recorded from the real test_engine runner."),
        "cases": built,
    }, indent=2), encoding="utf-8")
    print(f"\nBuilt {len(built)} cases -> {OUT}")
    if problems:
        print("\nPROBLEMS:")
        for p in problems:
            print(" -", p)
        return 1
    print("All validations OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
