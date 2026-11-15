"""Metric 11 — P95 Latency (30 timed /session runs).

30 real /session calls against the harness server on port 8766. Run #1 is the
COLD run (first request after server start); runs #2-30 are WARM. Reports
P50/P90/P95/max overall and for the warm subset, plus the hardware and model
chain used.

Written to eval/results/metric11_latency.json.
"""
import json
import os
import platform
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

BASE = "http://127.0.0.1:8766"
EVAL_DB = str(ROOT / "eval" / "eval_db.sqlite")
OUT = ROOT / "eval" / "results" / "metric11_latency.json"

PROBLEMS = [
    ("recursion", "Write a recursive function factorial(n) that returns n! for n >= 0. Example: factorial(5) = 120."),
    ("sorting", "Implement bubble_sort(nums) that sorts a list of integers in ascending order and returns it."),
    ("arrays_two_pointer", "Implement is_palindrome(s) that checks whether a string reads the same forwards and backwards."),
    ("recursion", "Write a recursive function fib(n) returning the nth Fibonacci number (fib(0)=0, fib(1)=1)."),
    ("sorting", "Implement selection_sort(nums) that sorts a list of integers in ascending order and returns it."),
    ("arrays_two_pointer", "Implement pair_sum(nums, target) that on a sorted list returns the indices of two numbers adding up to target, or None."),
    ("recursion", "Write a recursive function power(base, exp) that computes base raised to exp without using ** or pow()."),
    ("sorting", "Implement insertion_sort(nums) that sorts a list of integers in ascending order and returns it."),
    ("arrays_two_pointer", "Implement reverse_list(nums) that reverses a list in place and returns it."),
    ("recursion", "Write a recursive function sum_list(nums) that adds up all numbers in a list."),
    ("sorting", "Implement merge_sort(nums) that sorts a list of integers in ascending order and returns it."),
    ("arrays_two_pointer", "Implement remove_duplicates(nums) that on a sorted list removes duplicates in place and returns the new length."),
    ("recursion", "Write a recursive function reverse(s) that reverses a string using recursion."),
    ("sorting", "Implement quick_sort(nums) that sorts a list of integers in ascending order and returns it."),
    ("arrays_two_pointer", "Implement move_zeroes(nums) that moves all zeroes in a list to the end while keeping the order of the rest."),
    ("recursion", "Write a recursive function countdown(n) that prints n, n-1, ... down to 1 using recursion."),
    ("sorting", "Implement sort_desc(nums) that sorts a list of integers in descending order and returns it."),
    ("arrays_two_pointer", "Implement max_area(heights) that computes the largest container area between two lines (container with most water)."),
    ("recursion", "Write a recursive function gcd(a, b) computing the greatest common divisor via Euclid's algorithm."),
    ("sorting", "Implement cocktail_sort(nums) that sorts a list of integers in ascending order and returns it."),
    ("arrays_two_pointer", "Implement two_sum(nums, target) that returns the indices of the two numbers adding up to target, or None."),
    ("recursion", "Write a recursive function count_down_even(n) that prints even numbers from n down to 0 recursively."),
    ("sorting", "Implement gnome_sort(nums) that sorts a list of integers in ascending order and returns it."),
    ("arrays_two_pointer", "Implement sorted_squares(nums) that squares each number of a sorted list and returns the result sorted."),
    ("recursion", "Write a recursive function digit_sum(n) that adds the digits of n using recursion."),
    ("sorting", "Implement heap_sort(nums) that sorts a list of integers in ascending order and returns it."),
    ("arrays_two_pointer", "Implement intersect(nums1, nums2) that returns the common elements of two sorted lists."),
    ("recursion", "Write a recursive function is_palindrome(s) that checks a string using recursion."),
    ("sorting", "Implement shell_sort(nums) that sorts a list of integers in ascending order and returns it."),
    ("arrays_two_pointer", "Implement rotate_right(nums, k) that rotates a list to the right by k steps in place."),
]


def percentile(values, p):
    if not values:
        return 0.0
    s = sorted(values)
    k = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[k]


def main() -> int:
    runs = []
    for i, (concept, problem) in enumerate(PROBLEMS):
        learner = f"eval_lat_{i + 1:02d}"
        body = json.dumps({"learner_id": learner, "concept": concept,
                           "problem": problem, "db_path": EVAL_DB}).encode("utf-8")
        req = urllib.request.Request(BASE + "/session", data=body,
                                     headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=180) as res:
                data = json.loads(res.read().decode("utf-8") or "{}")
                ok = not data.get("rejected") and bool(data.get("output_path"))
        except Exception as exc:
            ok = False
            print(f"      error: {exc}")
        dt = round(time.time() - t0, 2)
        runs.append({"run": i + 1, "kind": "cold" if i == 0 else "warm",
                     "concept": concept, "ok": ok, "latency_s": dt})
        print(f"  run {i + 1:02d} ({'cold' if i == 0 else 'warm'}) {dt:6.2f}s ok={ok}")

    all_lat = [r["latency_s"] for r in runs]
    warm_lat = [r["latency_s"] for r in runs[1:]]

    from dsa_visualizer.config import settings  # noqa: E402
    from dsa_visualizer import llm as _llm  # noqa: E402
    env = {
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "llm_providers": {
            "groq_configured": settings.is_groq_configured,
            "openrouter_configured": settings.is_openrouter_configured,
        },
        "groq_model_chain": _llm.GROQ_MODEL_CHAIN,
        "openrouter_model_chain": _llm.OPENROUTER_MODEL_CHAIN,
    }

    result = {
        "metric": "P95 Latency (/session, real pipeline)",
        "n_runs": len(runs),
        "all": {
            "p50": percentile(all_lat, 50), "p90": percentile(all_lat, 90),
            "p95": percentile(all_lat, 95), "max": max(all_lat),
            "mean": round(sum(all_lat) / len(all_lat), 2),
        },
        "warm_only": {
            "p50": percentile(warm_lat, 50), "p90": percentile(warm_lat, 90),
            "p95": percentile(warm_lat, 95), "max": max(warm_lat),
            "mean": round(sum(warm_lat) / len(warm_lat), 2),
            "n": len(warm_lat),
        },
        "cold": {"run_1": runs[0]["latency_s"]},
        "environment": env,
        "runs": runs,
        "setup": ("Real /session pipeline over HTTP against the harness server on "
                  "port 8766. Run 1 = cold (first request after server start); "
                  "runs 2-30 = warm. Latency measured client-side around the "
                  "full request (guardrail + LLM codegen + trace + explain + "
                  "render)."),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\n===== Metric 11: Latency =====")
    print(f"Cold run 1: {runs[0]['latency_s']}s")
    print(f"Warm: p50={result['warm_only']['p50']}s p90={result['warm_only']['p90']}s "
          f"p95={result['warm_only']['p95']}s max={result['warm_only']['max']}s (n={len(warm_lat)})")
    print(f"Results -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
