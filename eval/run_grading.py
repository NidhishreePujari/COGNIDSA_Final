"""Metric 8 — Grading Accuracy.

Two halves, both graded by the production graders:
  objective (24): quiz_engine.grade_objective on hand-authored MCQ/MSQ with
                  frozen expected pass/fail decisions (deterministic).
  interview (12): tutor.judge_interview_answer on frozen learner answers with
                  frozen expected misconception labels (real LLM judge).

Result = correct grading decisions / 36. Written to
eval/results/metric8_grading.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from quiz_engine import grade_objective  # noqa: E402
from dsa_visualizer.tutor import judge_interview_answer  # noqa: E402
from fixtures_grading import GRADING_CASES  # noqa: E402

OUT = ROOT / "eval" / "results" / "metric8_grading.json"


def main() -> int:
    rows = []
    correct = 0
    total = 0

    print(f"Objective cases: {len(GRADING_CASES['objective'])} (deterministic grader)")
    for case in GRADING_CASES["objective"]:
        question = {"q_type": case["q_type"], "options": case["options"],
                    "correct_index": case["correct_index"]}
        try:
            grading = grade_objective(question, case["selected"])
            passed = grading["passed"]
            error = ""
        except ValueError as exc:
            passed = None
            error = str(exc)
        total += 1
        ok = passed == case["expected_passed"]
        correct += ok
        rows.append({"id": case["id"], "kind": "objective", "expected_passed": case["expected_passed"],
                     "got_passed": passed, "agreed": ok, "error": error, "note": case["note"]})
        print(f"  {'OK ' if ok else 'MISS'} {case['id']} expected={case['expected_passed']} got={passed}")

    print(f"Interview cases: {len(GRADING_CASES['interview'])} (LLM judge)")
    for case in GRADING_CASES["interview"]:
        try:
            judge = judge_interview_answer(
                concept=case["concept"],
                problem=case.get("problem") or case["question"],
                question=case["question"],
                key_points=case["key_points"],
                learner_answer=case["learner_answer"],
            )
            got = judge.get("misconception_id") or "NONE"
            if got not in ("NONE", case["expected_misconception"]):
                # stray taxonomy ids outside the label set count as wrong
                ok = False
            else:
                ok = got == case["expected_misconception"]
        except Exception as exc:
            got = f"ERROR:{type(exc).__name__}"
            ok = False
        total += 1
        correct += ok
        rows.append({"id": case["id"], "kind": "interview",
                     "expected": case["expected_misconception"], "got": got,
                     "agreed": ok, "note": case["note"]})
        print(f"  {'OK ' if ok else 'MISS'} {case['id']} expected={case['expected_misconception']} got={got}")

    result = {
        "metric": "Grading Accuracy",
        "n_cases": total,
        "correct": correct,
        "result": f"{correct}/{total}",
        "rate": round(correct / total, 4) if total else 0.0,
        "rows": rows,
        "setup": ("Objective: quiz_engine.grade_objective (the exact grader "
                  "/quiz/submit uses for MCQ/MSQ). Interview: "
                  "tutor.judge_interview_answer (the production LLM judge). "
                  "Expected decisions frozen before any run."),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\n===== Metric 8: Grading Accuracy =====")
    print(f"Result: {correct}/{total} = {correct / total:.1%}")
    print(f"Results -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
