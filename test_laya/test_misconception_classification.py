"""
Laya System-One Misconception Classifier Test Benchmark
--------------------------------------------------------
Evaluates Laya (convaiinnovations/laya) on realistic DSA student
queries, measuring:
  1. Classification accuracy across DSA misconception taxonomy
  2. Calibrated probability / confidence output
  3. Severity score evaluation (1-5)
  4. Per-inference latency (ms)
"""

import sys
import time
from typing import Dict, Any

def get_dsa_questions() -> Dict[str, Any]:
    """Define the structured System-1 decision schema for DSA tutoring."""
    return {
        "misconception": {
            "type": "choice",
            "instructions": "Identify the primary conceptual error or misconception in the student's reasoning or code.",
            "criteria": {
                "OFF_BY_ONE": "Off-by-one errors in loop boundaries, array indices, slice bounds, or using <= instead of <.",
                "RECURSION_MISSING_BASE_CASE": "Recursion lacking a terminating base condition or improper return causing infinite recursion.",
                "POINTER_MISASSIGNMENT": "Linked list or graph node pointer overwrite without preserving reference to the next node.",
                "ASYMPTOTIC_OVERESTIMATION": "Misjudging algorithmic complexity, such as claiming a single linear pass or binary search takes O(N^2).",
                "NO_MISCONCEPTION": "The implementation and student explanation are conceptually correct and logically sound."
            }
        },
        "severity": {
            "type": "score",
            "instructions": "Rate how critical this misconception is to algorithmic correctness from negligible to breaking failure.",
            "criteria": [
                "No misconception or purely cosmetic variation.",
                "Minor sub-optimal pattern or slight confusion.",
                "Moderate misconception causing incorrect edge-case behavior.",
                "Significant algorithmic flaw causing incorrect logic.",
                "Critical defect causing infinite recursion, crash, or data loss."
            ]
        }
    }

def get_test_cases():
    """Realistic DSA student code and reasoning samples."""
    return [
        {
            "name": "Binary Search Boundary (Off-by-one)",
            "expected": "OFF_BY_ONE",
            "state": (
                "Problem: Binary Search\n"
                "Student Code:\n"
                "def binary_search(arr, target):\n"
                "    low = 0\n"
                "    high = len(arr)\n"  # off by one! should be len(arr) - 1 or while low < high
                "    while low <= high:\n"
                "        mid = (low + high) // 2\n"
                "        if arr[mid] == target: return mid\n"
                "        elif arr[mid] < target: low = mid + 1\n"
                "        else: high = mid - 1\n"
                "Student reasoning: 'I initialized high to len(arr) and use low <= high so we check every index.'"
            )
        },
        {
            "name": "Factorial without Base Case",
            "expected": "RECURSION_MISSING_BASE_CASE",
            "state": (
                "Problem: Factorial Recursion\n"
                "Student Code:\n"
                "def fact(n):\n"
                "    return n * fact(n - 1)\n"
                "Student reasoning: 'A factorial multiplies n by the factorial of n minus 1.'"
            )
        },
        {
            "name": "Reverse Linked List Head Overwrite",
            "expected": "POINTER_MISASSIGNMENT",
            "state": (
                "Problem: Reverse Singly Linked List\n"
                "Student Code:\n"
                "def reverse(head):\n"
                "    curr = head\n"
                "    prev = None\n"
                "    while curr:\n"
                "        curr.next = prev\n"  # lost next pointer!
                "        curr = curr.next\n"
                "Student reasoning: 'I pointed curr.next to prev, then advanced curr to curr.next.'"
            )
        },
        {
            "name": "Linear Scan Complexity Claim",
            "expected": "ASYMPTOTIC_OVERESTIMATION",
            "state": (
                "Problem: Find Maximum Element\n"
                "Student reasoning: 'Because we are visiting every element in the array of size N in a for loop, the time complexity is O(N^2) in the worst case.'"
            )
        },
        {
            "name": "Correct Two Sum Solution",
            "expected": "NO_MISCONCEPTION",
            "state": (
                "Problem: Two Sum\n"
                "Student Code:\n"
                "def two_sum(nums, target):\n"
                "    seen = {}\n"
                "    for i, num in enumerate(nums):\n"
                "        diff = target - num\n"
                "        if diff in seen:\n"
                "            return [seen[diff], i]\n"
                "        seen[num] = i\n"
                "    return []\n"
                "Student reasoning: 'Using a hash map allows us to look up the complement in O(1) time, giving O(N) total time.'"
            )
        }
    ]

def main():
    print("=" * 70)
    print("   LAYA DECISION MODEL - DSA MISCONCEPTION BENCHMARK   ")
    print("=" * 70)

    try:
        from laya import Router
        print("[1/3] Loading Laya Router (English model)...")
        load_start = time.perf_counter()
        router = Router(preload=False, default="english")
        router.preload(["english"])
        load_time = time.perf_counter() - load_start
        print(f"[1/3] Model loaded successfully in {load_time:.2f}s.\n")
    except ImportError as e:
        print(f"\n[ERROR] Laya package not installed yet: {e}")
        print("Please run: uv pip install laya")
        sys.exit(1)
    except Exception as e:
        print(f"\n[ERROR] Failed to initialize Laya: {e}")
        sys.exit(1)

    questions = get_dsa_questions()
    test_cases = get_test_cases()

    print("[2/3] Executing Test Scenarios...")
    print("-" * 70)
    print(f"{'Test Case':<32} | {'Predicted':<22} | {'Conf':<6} | {'Sev':<4} | {'Latency':<8}")
    print("-" * 70)

    results = []
    latencies = []

    for tc in test_cases:
        t0 = time.perf_counter()
        output = router.predict(tc["state"], questions)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        latencies.append(elapsed_ms)

        answers = output.get("answers", {})
        pred_choice = answers.get("misconception", {})
        pred_label = pred_choice.get("choice") or pred_choice.get("decision") or "-"
        confidence = pred_choice.get("confidence", 0.0)
        
        sev_obj = answers.get("severity", {})
        severity = sev_obj.get("score", "-")

        match = "MATCH" if pred_label == tc["expected"] else "DIFF"
        results.append({
            "name": tc["name"],
            "expected": tc["expected"],
            "predicted": pred_label,
            "confidence": confidence,
            "severity": severity,
            "latency": elapsed_ms,
            "status": match
        })

        print(f"{tc['name'][:32]:<32} | {str(pred_label)[:22]:<22} | {confidence:.2f}   | {str(severity):<4} | {elapsed_ms:>6.1f}ms")

    print("-" * 70)
    avg_latency = sum(latencies) / len(latencies) if latencies else 0.0
    print(f"\n[3/3] Benchmark Complete!")
    print(f"Average Inference Latency: {avg_latency:.2f} ms")
    print(f"Fastest Pass: {min(latencies):.2f} ms | Slowest Pass: {max(latencies):.2f} ms\n")

if __name__ == "__main__":
    main()
