"""Quick smoke test for test_engine (scratch, not part of the test suite)."""
import json
import test_engine as te

# 1. fallback suite validates
suite = te.fallback_suite("recursion")
print("fallback valid:", te.validate_reference(suite))
print("cases:", [(c["name"], c["hidden"], c["expected"]) for c in suite["cases"]])

# 2. correct solution -> all pass
good = "def power(b, e):\n    if e == 0:\n        return 1\n    return b * power(b, e - 1)\n"
res = te.evaluate_submission(good, suite)
print("good passes:", [r["passed"] for r in res])

# 3. wrong solution -> mix
bad = "def power(b, e):\n    return b * e\n"
res2 = te.evaluate_submission(bad, suite)
print("bad passes:", [r["passed"] for r in res2])
print("scrubbed hidden leak check:", json.dumps(te.scrub_results_for_client(res2, suite)[3], default=str)[:220])

# 4. infinite loop -> timeout
inf = "def power(b, e):\n    x = 0\n    while True:\n        x += 1\n    return x\n"
res3 = te.evaluate_submission(inf, suite)
print("infinite:", [(r["passed"], (r["error"] or "")[:60]) for r in res3][:2])

# 5. unbounded recursion
deep = "def power(b, e):\n    return b * power(b, e - 1)\n"
res4 = te.evaluate_submission(deep, suite)
print("recursion:", [(r["passed"], (r["error"] or "")[:64]) for r in res4][:2])

# 6. safety gate
print("safety:", te.check_submission_safety("import os\nos.system('dir')"))

# 7. output normalization: tuple vs list
suite_sort = te.fallback_suite("sorting")
sol = "def sort_list(nums):\n    return sorted(tuple(nums))\n"
res5 = te.evaluate_submission(sol, suite_sort)
print("tuple-vs-list passes:", [r["passed"] for r in res5])
