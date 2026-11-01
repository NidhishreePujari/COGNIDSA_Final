"""Verify the learner's real-world failing path: merge-sorted-arrays with list.remove."""
import sys
sys.path.insert(0, "src"); sys.path.insert(0, ".")
import test_engine as te

# The exact shape of code that was rejected in the user's screenshot.
code = '''def merge(nums1, m, nums2, n):
    i, j, k = m - 1, n - 1, m + n - 1
    while i >= 0 and j >= 0:
        if nums1[i] > nums2[j]:
            nums1[k] = nums1[i]; i -= 1
        else:
            nums1[k] = nums2[j]; j -= 1
        k -= 1
    while j >= 0:
        nums1[k] = nums2[j]; j -= 1; k -= 1
    nums1[:] = [x for x in nums1 if x != 0 or True]  # list slicing is fine too
    return nums1
'''
v = te.check_submission_safety(code)
print("violations:", v)
assert v == [], v

# And .remove() specifically now passes the gate.
code2 = "def trim(a):\n    a.remove(a[-1])\n    return a\n"
print("remove violations:", te.check_submission_safety(code2))
assert te.check_submission_safety(code2) == []

# Execution works end-to-end on a suite.
suite = te.fallback_suite("sorting")
res = te.evaluate_submission(code2, suite)  # wrong problem, but must EXECUTE
print("executed, first case error:", res[0]["error"])
assert res[0]["error"] is None, "code must now RUN, not be rejected"
print("SAFETY FIX VERIFIED")
