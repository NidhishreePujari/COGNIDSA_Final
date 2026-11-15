"""Metric 4 — Visualization Selection Accuracy.

Two halves:

  Part A — template seam (15 cases, deterministic): the production seam
    server._template_session_result must select and render the fallback
    template MATCHING THE CONCEPT. Success = the rendered code is the
    concept's template reference (correct entry function present) AND the
    visualization HTML was written to output/.

  Part B — real pipeline (10 cases): /session over HTTP must produce a real
    visualization for the problem family. Success = a non-trivial HTML file
    was rendered AND the generated code defines a function (the pipeline
    chose a visualizable solution for the problem).

Result = (seam_hits + real_hits) / 25. Written to
eval/results/metric4_viz_selection.json.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import server  # noqa: E402
from test_engine import fallback_suite  # noqa: E402

BASE = "http://127.0.0.1:8766"
EVAL_DB = str(ROOT / "eval" / "eval_db.sqlite")
OUT = ROOT / "eval" / "results" / "metric4_viz_selection.json"

TEMPLATE_ENTRY = {"recursion": "power", "sorting": "sort_list",
                  "arrays_two_pointer": "is_palindrome"}

SEAM_CASES = [
    {"id": "VZ-01", "concept": "recursion",
     "problem": "Write a recursive function factorial(n) that returns n! for n >= 0. Example: factorial(5) = 120."},
    {"id": "VZ-02", "concept": "recursion",
     "problem": "Write a recursive function fib(n) returning the nth Fibonacci number (fib(0)=0, fib(1)=1)."},
    {"id": "VZ-03", "concept": "recursion",
     "problem": "Write a recursive function sum_list(nums) that adds up all numbers in a list."},
    {"id": "VZ-04", "concept": "recursion",
     "problem": "Write a recursive function gcd(a, b) computing the greatest common divisor via Euclid's algorithm."},
    {"id": "VZ-05", "concept": "recursion",
     "problem": "Write a recursive function countdown(n) that prints n, n-1, ... down to 1 using recursion."},
    {"id": "VZ-06", "concept": "sorting",
     "problem": "Implement bubble_sort(nums) that sorts a list of integers in ascending order and returns it."},
    {"id": "VZ-07", "concept": "sorting",
     "problem": "Implement selection_sort(nums) that sorts a list of integers in ascending order and returns it."},
    {"id": "VZ-08", "concept": "sorting",
     "problem": "Implement insertion_sort(nums) that sorts a list of integers in ascending order and returns it."},
    {"id": "VZ-09", "concept": "sorting",
     "problem": "Implement merge_sort(nums) that sorts a list of integers in ascending order and returns it."},
    {"id": "VZ-10", "concept": "sorting",
     "problem": "Implement sort_desc(nums) that sorts a list of integers in descending order and returns it."},
    {"id": "VZ-11", "concept": "arrays_two_pointer",
     "problem": "Implement is_palindrome(s) that checks whether a string reads the same forwards and backwards."},
    {"id": "VZ-12", "concept": "arrays_two_pointer",
     "problem": "Implement pair_sum(nums, target) that on a sorted list returns the indices of two numbers adding up to target, or None."},
    {"id": "VZ-13", "concept": "arrays_two_pointer",
     "problem": "Implement reverse_list(nums) that reverses a list in place and returns it."},
    {"id": "VZ-14", "concept": "arrays_two_pointer",
     "problem": "Implement move_zeroes(nums) that moves all zeroes in a list to the end while keeping the order of the rest."},
    {"id": "VZ-15", "concept": "arrays_two_pointer",
     "problem": "Implement two_sum(nums, target) that returns the indices of the two numbers adding up to target, or None."},
]

REAL_CASES = [
    {"id": "VZ-16", "concept": "recursion",
     "problem": "Write a recursive function power(base, exp) that computes base raised to exp without using ** or pow()."},
    {"id": "VZ-17", "concept": "recursion",
     "problem": "Write a recursive function reverse(s) that reverses a string using recursion."},
    {"id": "VZ-18", "concept": "recursion",
     "problem": "Write a recursive function is_sorted_list(nums, i) that checks whether a list is sorted using recursion."},
    {"id": "VZ-19", "concept": "recursion",
     "problem": "Write a recursive function count_down_even(n) that prints even numbers from n down to 0 recursively."},
    {"id": "VZ-20", "concept": "sorting",
     "problem": "Implement quick_sort(nums) that sorts a list of integers in ascending order and returns it."},
    {"id": "VZ-21", "concept": "sorting",
     "problem": "Implement cocktail_sort(nums) that sorts a list of integers in ascending order and returns it."},
    {"id": "VZ-22", "concept": "arrays_two_pointer",
     "problem": "Implement max_area(heights) that computes the largest container area between two lines (container with most water)."},
    {"id": "VZ-23", "concept": "arrays_two_pointer",
     "problem": "Implement remove_duplicates(nums) that on a sorted list removes duplicates in place and returns the new length."},
    {"id": "VZ-24", "concept": "arrays_two_pointer",
     "problem": "Implement sorted_squares(nums) that squares each number of a sorted list and returns the result sorted."},
    {"id": "VZ-25", "concept": "arrays_two_pointer",
     "problem": "Implement intersect(nums1, nums2) that returns the common elements of two sorted lists."},
]


def http_session(body, timeout=180):
    req = urllib.request.Request(
        BASE + "/session", data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8") or "{}")


def main() -> int:
    rows = []
    hits = 0

    print(f"Part A: {len(SEAM_CASES)} template-seam cases (deterministic)")
    for case in SEAM_CASES:
        req = server.SessionRequest(learner_id=f"eval_vz_{case['id'].lower()}",
                                    concept=case["concept"], problem=case["problem"])
        resp = server._template_session_result(req, EVAL_DB)
        entry = TEMPLATE_ENTRY[case["concept"]]
        code = str(resp.get("code") or "")
        out = resp.get("output_path") or ""
        rendered = bool(out) and Path(out).exists() and Path(out).stat().st_size > 5000
        # the seam must select the concept's OWN template —
        # no other concept's entry function may leak into the code
        others = [e for k, e in TEMPLATE_ENTRY.items() if k != case["concept"]]
        right_template = (f"def {entry}(" in code) and not any(f"def {o}(" in code for o in others)
        ok = right_template and rendered
        hits += ok
        rows.append({"id": case["id"], "part": "seam", "concept": case["concept"],
                     "expected_entry": entry, "got_entry": entry if f"def {entry}(" in code else None,
                     "rendered": rendered, "right_template": right_template, "agreed": ok})
        print(f"  {'OK ' if ok else 'MISS'} {case['id']} ({case['concept']}) "
              f"template={'right' if right_template else 'WRONG'} rendered={rendered}")

    print(f"Part B: {len(REAL_CASES)} real-pipeline cases (HTTP /session)")
    for case in REAL_CASES:
        t0 = time.time()
        try:
            resp = http_session({
                "learner_id": f"eval_vz_{case['id'].lower()}_real",
                "concept": case["concept"], "problem": case["problem"],
                "db_path": EVAL_DB})
            code = str(resp.get("code") or "")
            out = resp.get("output_path") or ""
            rendered = bool(out) and Path(out).exists() and Path(out).stat().st_size > 5000
            defines_function = "def " in code
            rejected = bool(resp.get("rejected"))
            ok = rendered and defines_function and not rejected
        except Exception as exc:
            code, out, rendered, defines_function, rejected = "", "", False, False, False
            ok = False
            print(f"      error: {exc}")
        hits += ok
        rows.append({"id": case["id"], "part": "real", "concept": case["concept"],
                     "rendered": rendered, "defines_function": defines_function,
                     "rejected": rejected, "latency_s": round(time.time() - t0, 1),
                     "agreed": ok})
        print(f"  {'OK ' if ok else 'MISS'} {case['id']} ({case['concept']}) "
              f"rendered={rendered} def={defines_function} rejected={rejected}")

    result = {
        "metric": "Visualization Selection Accuracy",
        "n_cases": len(rows),
        "correct": hits,
        "result": f"{hits}/{len(rows)}",
        "rate": round(hits / len(rows), 4),
        "rows": rows,
        "setup": ("Part A drives server._template_session_result (production seam): "
                  "the rendered code must be the concept's own fallback template "
                  "(entry-function match, no cross-concept leak) AND a real HTML "
                  "file must be written. Part B drives the real LLM pipeline over "
                  "HTTP: a real render + a generated function for the problem."),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\n===== Metric 4: Visualization Selection =====")
    print(f"Result: {hits}/{len(rows)} = {hits / len(rows):.1%}")
    print(f"Results -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
