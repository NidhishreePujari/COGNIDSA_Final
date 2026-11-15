# Frozen cases for Metric 9 (Execution Correctness).
#
# 28 functions: 14 hand-verified CORRECT implementations and 14 hand-verified
# BUGGY variants of the same functions. Test inputs include edge cases
# (empty, single element, duplicates, negatives) with expected outputs
# computed BY HAND before any run.
#
# Metric 9 scoring: the runner's verdict must match the frozen verdict —
#   correct -> every case passes AND actual == expected on every case
#   buggy   -> at least one case fails
# Result = functions where the runner agreed / 28.

CORRECT = []


def _correct(fid, entry, code, cases, note):
    CORRECT.append({
        "id": fid, "kind": "correct", "entry_function": entry,
        "code": code, "cases": cases, "note": note,
    })


_correct("EX-01", "add_all", "def add_all(nums):\n    total = 0\n    for x in nums:\n        total += x\n    return total\n",
         [("empty", [[]], 0), ("single", [[5]], 5), ("negatives", [[-1, 1, 2]], 2), ("dups", [[3, 3, 3]], 9)],
         "sum with edge cases")

_correct("EX-02", "max_value", "def max_value(nums):\n    if not nums:\n        return None\n    m = nums[0]\n    for x in nums[1:]:\n        if x > m:\n            m = x\n    return m\n",
         [("empty", [[]], None), ("single", [[7]], 7), ("all_negative", [[-5, -2, -9]], -2), ("mixed", [[3, 9, 2]], 9)],
         "max, None on empty")

_correct("EX-03", "count_vowels", "def count_vowels(s):\n    n = 0\n    for c in s.lower():\n        if c in \"aeiou\":\n            n += 1\n    return n\n",
         [("empty", [""], 0), ("none", ["xyz"], 0), ("mixed_case", ["Hello World"], 3), ("all_upper", ["AEIOU"], 5)],
         "case-insensitive vowel count")

_correct("EX-04", "digit_sum", "def digit_sum(n):\n    n = abs(n)\n    s = 0\n    while n > 0:\n        s += n % 10\n        n //= 10\n    return s\n",
         [("zero", [0], 0), ("single", [7], 7), ("negative", [-123], 6), ("multi", [999], 27)],
         "digit sum, negatives via abs")

_correct("EX-05", "fib", "def fib(n):\n    if n <= 1:\n        return n\n    a, b = 0, 1\n    for _ in range(n - 1):\n        a, b = b, a + b\n    return b\n",
         [("n0", [0], 0), ("n1", [1], 1), ("n10", [10], 55)],
         "iterative fibonacci")

_correct("EX-06", "binary_search", "def binary_search(nums, target):\n    lo, hi = 0, len(nums) - 1\n    while lo <= hi:\n        mid = (lo + hi) // 2\n        if nums[mid] == target:\n            return mid\n        if nums[mid] < target:\n            lo = mid + 1\n        else:\n            hi = mid - 1\n    return -1\n",
         [("empty", [[], 5], -1), ("single_hit", [[5], 5], 0), ("hit", [[1, 3, 5, 7], 5], 2), ("miss", [[1, 3, 5, 7], 4], -1)],
         "classic binary search")

_correct("EX-07", "is_sorted", "def is_sorted(nums):\n    for i in range(len(nums) - 1):\n        if nums[i] > nums[i + 1]:\n            return False\n    return True\n",
         [("empty", [[]], True), ("single", [[1]], True), ("sorted", [[1, 2, 3]], True), ("unsorted", [[1, 3, 2]], False), ("equal_ok", [[1, 1, 2]], True)],
         "non-strict sortedness")

_correct("EX-08", "merge_sorted", "def merge_sorted(a, b):\n    out = []\n    i = j = 0\n    while i < len(a) and j < len(b):\n        if a[i] <= b[j]:\n            out.append(a[i])\n            i += 1\n        else:\n            out.append(b[j])\n            j += 1\n    out.extend(a[i:])\n    out.extend(b[j:])\n    return out\n",
         [("both_empty", [[], []], []), ("singles", [[1], [2]], [1, 2]), ("interleave", [[1, 3], [2, 4]], [1, 2, 3, 4]), ("dups", [[2, 2], [2]], [2, 2, 2])],
         "stable merge of two sorted lists")

_correct("EX-09", "unique_consecutive", "def unique_consecutive(nums):\n    result = []\n    for x in nums:\n        if not result or x != result[-1]:\n            result.append(x)\n    return result\n",
         [("empty", [[]], []), ("single", [[5]], [5]), ("runs", [[1, 1, 2, 2, 2, 3]], [1, 2, 3]), ("non_consecutive_dups", [[1, 2, 2, 1]], [1, 2, 1])],
         "collapse consecutive duplicates only")

_correct("EX-10", "second_largest", "def second_largest(nums):\n    if len(nums) < 2:\n        return None\n    best = second = None\n    for x in nums:\n        if best is None or x > best:\n            second = best\n            best = x\n        elif x != best and (second is None or x > second):\n            second = x\n    return second\n",
         [("two", [[1, 2]], 1), ("all_equal", [[5, 5]], None), ("mixed", [[3, 9, 2]], 3), ("dup_max", [[9, 9, 2]], 2), ("four", [[1, 2, 3, 4]], 3)],
         "second largest, distinct values")

_correct("EX-11", "reverse_words", "def reverse_words(s):\n    return \" \".join(s.split()[::-1])\n",
         [("two_words", ["hello world"], "world hello"), ("spaces", ["   a  b "], "b a"), ("single", ["Hi"], "Hi"), ("empty", [""], "")],
         "reverse word order, normalize spaces")

_correct("EX-12", "clamp", "def clamp(n, lo, hi):\n    return max(lo, min(n, hi))\n",
         [("inside", [2, 0, 3], 2), ("above", [5, 0, 3], 3), ("below", [-1, 0, 3], 0), ("at_bounds", [3, 0, 3], 3)],
         "clamp into [lo, hi]")

_correct("EX-13", "sum_evens", "def sum_evens(nums):\n    s = 0\n    for x in nums:\n        if x % 2 == 0:\n            s += x\n    return s\n",
         [("empty", [[]], 0), ("no_evens", [[1, 3]], 0), ("mixed", [[2, 4, 5]], 6), ("negative_even", [[-2]], -2)],
         "sum of even values")

_correct("EX-14", "str_to_int", "def str_to_int(s):\n    s = s.strip()\n    sign = 1\n    if s and s[0] in \"+-\":\n        if s[0] == \"-\":\n            sign = -1\n        s = s[1:]\n    n = 0\n    for c in s:\n        n = n * 10 + (ord(c) - ord(\"0\"))\n    return sign * n\n",
         [("positive", ["42"], 42), ("negative", ["-7"], -7), ("zero", ["0"], 0), ("plus", ["+9"], 9)],
         "manual string-to-int with sign")


BUGGY = []


def _buggy(fid, entry, code, cases, note, fails):
    BUGGY.append({
        "id": fid, "kind": "buggy", "entry_function": entry,
        "code": code, "cases": cases, "note": note,
        "hand_verified_failing_cases": fails,
    })


# Skips the last element when summing.
_buggy("EX-15", "add_all", "def add_all(nums):\n    total = 0\n    for x in nums[:-1]:\n        total += x\n    return total\n",
       [("empty", [[]], 0), ("single", [[5]], 5), ("negatives", [[-1, 1, 2]], 2), ("dups", [[3, 3, 3]], 9)],
       "nums[:-1] drops the final element", ["single", "negatives", "dups"])

# m starts at 0, so all-negative inputs report 0 instead of the max (and empty
# returns 0 instead of None).
_buggy("EX-16", "max_value", "def max_value(nums):\n    m = 0\n    for x in nums:\n        if x > m:\n            m = x\n    return m\n",
       [("empty", [[]], None), ("single", [[7]], 7), ("all_negative", [[-5, -2, -9]], -2), ("mixed", [[3, 9, 2]], 9)],
       "seed value 0 + no empty guard", ["empty", "all_negative"])

# No .lower(): uppercase vowels not counted.
_buggy("EX-17", "count_vowels", "def count_vowels(s):\n    n = 0\n    for c in s:\n        if c in \"aeiou\":\n            n += 1\n    return n\n",
       [("empty", [""], 0), ("none", ["xyz"], 0), ("mixed_case", ["Hello World"], 3), ("all_upper", ["AEIOU"], 5)],
       "missing case normalization", ["all_upper"])

# No abs(): negative inputs fall through the loop and return 0.
_buggy("EX-18", "digit_sum", "def digit_sum(n):\n    s = 0\n    while n > 0:\n        s += n % 10\n        n //= 10\n    return s\n",
       [("zero", [0], 0), ("single", [7], 7), ("negative", [-123], 6), ("multi", [999], 27)],
       "negative n never enters the loop", ["negative"])

# Seeded a=1,b=1: fib(0) returns 1 and the sequence is shifted by one.
_buggy("EX-19", "fib", "def fib(n):\n    if n <= 1:\n        return 1\n    a, b = 1, 1\n    for _ in range(n - 1):\n        a, b = b, a + b\n    return b\n",
       [("n0", [0], 0), ("n1", [1], 1), ("n10", [10], 55)],
       "wrong base case for n=0", ["n0", "n10"])

# Linear scan that misses a match at index 0 (i > 0 condition).
_buggy("EX-20", "binary_search", "def binary_search(nums, target):\n    for i in range(len(nums)):\n        if nums[i] == target and i > 0:\n            return i\n    return -1\n",
       [("empty", [[], 5], -1), ("single_hit", [[5], 5], 0), ("hit", [[1, 3, 5, 7], 5], 2), ("miss", [[1, 3, 5, 7], 4], -1)],
       "i > 0 skips the first element", ["single_hit"])

# range(len(nums)) walks one past the end -> IndexError on every non-empty list.
_buggy("EX-21", "is_sorted", "def is_sorted(nums):\n    for i in range(len(nums)):\n        if nums[i] > nums[i + 1]:\n            return False\n    return True\n",
       [("empty", [[]], True), ("single", [[1]], True), ("sorted", [[1, 2, 3]], True), ("unsorted", [[1, 3, 2]], False), ("equal_ok", [[1, 1, 2]], True)],
       "off-by-one loop bound (IndexError)", ["single", "sorted", "equal_ok"])

# Forgets to extend with b's tail.
_buggy("EX-22", "merge_sorted", "def merge_sorted(a, b):\n    out = []\n    i = j = 0\n    while i < len(a) and j < len(b):\n        if a[i] <= b[j]:\n            out.append(a[i])\n            i += 1\n        else:\n            out.append(b[j])\n            j += 1\n    out.extend(a[i:])\n    return out\n",
       [("both_empty", [[], []], []), ("singles", [[1], [2]], [1, 2]), ("interleave", [[1, 3], [2, 4]], [1, 2, 3, 4]), ("dups", [[2, 2], [2]], [2, 2, 2])],
       "missing out.extend(b[j:])", ["singles", "dups"])

# Compares against result[0] instead of result[-1].
_buggy("EX-23", "unique_consecutive", "def unique_consecutive(nums):\n    result = []\n    for x in nums:\n        if not result or x != result[0]:\n            result.append(x)\n    return result\n",
       [("empty", [[]], []), ("single", [[5]], [5]), ("runs", [[1, 1, 2, 2, 2, 3]], [1, 2, 3]), ("non_consecutive_dups", [[1, 2, 2, 1]], [1, 2, 1])],
       "wrong comparison anchor (result[0])", ["runs", "non_consecutive_dups"])

# sorted(set(...)) raises IndexError when every value is equal.
_buggy("EX-24", "second_largest", "def second_largest(nums):\n    if len(nums) < 2:\n        return None\n    vals = sorted(set(nums))\n    return vals[-2]\n",
       [("two", [[1, 2]], 1), ("all_equal", [[5, 5]], None), ("mixed", [[3, 9, 2]], 3), ("dup_max", [[9, 9, 2]], 2), ("four", [[1, 2, 3, 4]], 3)],
       "set() collapses duplicates -> IndexError on [5,5]", ["all_equal"])

# .reverse() returns None; joining NoneType crashes on any multi-word string.
_buggy("EX-25", "reverse_words", "def reverse_words(s):\n    words = s.split()\n    words = words.reverse()\n    return \" \".join(words)\n",
       [("two_words", ["hello world"], "world hello"), ("spaces", ["   a  b "], "b a"), ("single", ["Hi"], "Hi"), ("empty", [""], "")],
       "words.reverse() result discarded (None)", ["two_words", "spaces", "single"])

# min/max swapped: clamps into the wrong direction entirely.
_buggy("EX-26", "clamp", "def clamp(n, lo, hi):\n    return min(lo, max(n, hi))\n",
       [("inside", [2, 0, 3], 2), ("above", [5, 0, 3], 3), ("below", [-1, 0, 3], 0), ("at_bounds", [3, 0, 3], 3)],
       "min/max inverted", ["inside", "below", "at_bounds"])

# x % 2 is truthy for ODD values, so odds are summed instead of evens.
_buggy("EX-27", "sum_evens", "def sum_evens(nums):\n    s = 0\n    for x in nums:\n        if x % 2:\n            s += x\n    return s\n",
       [("empty", [[]], 0), ("no_evens", [[1, 3]], 0), ("mixed", [[2, 4, 5]], 6), ("negative_even", [[-2]], -2)],
       "parity test inverted (x % 2 truthy = odd)", ["no_evens", "mixed", "negative_even"])

# Sign is parsed but never applied.
_buggy("EX-28", "str_to_int", "def str_to_int(s):\n    s = s.strip()\n    sign = 1\n    if s and s[0] in \"+-\":\n        if s[0] == \"-\":\n            sign = -1\n        s = s[1:]\n    n = 0\n    for c in s:\n        n = n * 10 + (ord(c) - ord(\"0\"))\n    return n\n",
       [("positive", ["42"], 42), ("negative", ["-7"], -7), ("zero", ["0"], 0), ("plus", ["+9"], 9)],
       "parsed sign never multiplied in", ["negative"])


CASES = CORRECT + BUGGY

