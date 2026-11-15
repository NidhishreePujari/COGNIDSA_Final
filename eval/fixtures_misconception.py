# Frozen ground-truth set for Metric 1 (Misconception Detection, Macro F1).
#
# Labels were fixed BEFORE any system run. Each case: learner code + a mini
# test suite with hand-verified expected outputs. The builder runs every case
# through the real runner (evaluate_submission) to record the summary the
# detector would see in production; the metric then replays those summaries
# through analyze_test_submission and scores against expected_misconception.
#
# Labeling rule: expected_misconception = the taxonomy ID whose behavioral
# signature the code exhibits; "NONE" = correct implementation (all pass).

CASES = []

# ---------------------------------------------------------------- REC family
CASES += [
    {
        "id": "REC-01-a", "concept": "recursion", "expected_misconception": "REC-01",
        "problem": ("Compute base raised to a non-negative integer exponent using "
                    "recursion. Implement power(base, exp) where exp >= 0. "
                    "Example: power(2, 10) -> 1024, power(5, 0) -> 1."),
        "entry_function": "power",
        "cases": [
            {"name": "c1", "input": [2, 3], "expected": 8, "hidden": False},
            {"name": "c2", "input": [5, 0], "expected": 1, "hidden": False},
        ],
        "code": "def power(base, exp):\n    return base * power(base, exp - 1)\n",
        "signature": "No base case at all — recursion never terminates (RecursionError).",
    },
    {
        "id": "REC-01-b", "concept": "recursion", "expected_misconception": "REC-01",
        "problem": ("Compute base raised to a non-negative integer exponent using "
                    "recursion. Implement power(base, exp) where exp >= 0. "
                    "Example: power(2, 10) -> 1024, power(5, 0) -> 1."),
        "entry_function": "power",
        "cases": [
            {"name": "c1", "input": [2, 3], "expected": 8, "hidden": False},
            {"name": "c2", "input": [5, 0], "expected": 1, "hidden": False},
        ],
        "code": ("def power(base, exp):\n"
                 "    result = base * power(base, exp - 1)\n"
                 "    if exp == 0:\n"
                 "        return 1\n"
                 "    return result\n"),
        "signature": "Base-case return placed AFTER the recursive call block — unreachable ordering.",
    },
    {
        "id": "REC-01-c", "concept": "recursion", "expected_misconception": "REC-01",
        "problem": ("Compute base raised to a non-negative integer exponent using "
                    "recursion. Implement power(base, exp) where exp >= 0. "
                    "Example: power(2, 10) -> 1024, power(5, 0) -> 1."),
        "entry_function": "power",
        "cases": [
            {"name": "c1", "input": [2, 3], "expected": 8, "hidden": False},
            {"name": "c2", "input": [5, 0], "expected": 1, "hidden": False},
        ],
        "code": ("def power(base, exp):\n"
                 "    if exp == 1:\n"
                 "        return base\n"
                 "    return base * power(base, exp - 1)\n"),
        "signature": "Assumes termination at the logical boundary exp=0 without checking it (base only at exp==1).",
    },
    {
        "id": "REC-02-a", "concept": "recursion", "expected_misconception": "REC-02",
        "problem": ("Compute base raised to a non-negative integer exponent using "
                    "recursion. Implement power(base, exp) where exp >= 0. "
                    "Example: power(2, 10) -> 1024, power(5, 0) -> 1."),
        "entry_function": "power",
        "cases": [
            {"name": "c1", "input": [2, 3], "expected": 8, "hidden": False},
            {"name": "c2", "input": [5, 0], "expected": 1, "hidden": False},
        ],
        "code": ("def power(base, exp):\n"
                 "    if exp == 0:\n"
                 "        return 1\n"
                 "    result = base * power(base, exp - 1)\n"),
        "signature": "Recursive result computed but never returned — passive return.",
    },
    {
        "id": "REC-02-b", "concept": "recursion", "expected_misconception": "REC-02",
        "problem": ("Compute base raised to a non-negative integer exponent using "
                    "recursion. Implement power(base, exp) where exp >= 0. "
                    "Example: power(2, 10) -> 1024, power(5, 0) -> 1."),
        "entry_function": "power",
        "cases": [
            {"name": "c1", "input": [2, 3], "expected": 8, "hidden": False},
            {"name": "c2", "input": [5, 0], "expected": 1, "hidden": False},
        ],
        "code": ("def power_helper(base, exp):\n"
                 "    if exp == 0:\n"
                 "        return 1\n"
                 "    return base * power_helper(base, exp - 1)\n"
                 "def power(base, exp):\n"
                 "    power_helper(base, exp)\n"),
        "signature": "Calls a recursive helper without returning its evaluation result.",
    },
    {
        "id": "REC-02-c", "concept": "recursion", "expected_misconception": "REC-02",
        "problem": ("Compute the factorial of n recursively. Implement factorial(n) "
                    "where n >= 0. Example: factorial(4) -> 24, factorial(0) -> 1."),
        "entry_function": "factorial",
        "cases": [
            {"name": "c1", "input": [4], "expected": 24, "hidden": False},
            {"name": "c2", "input": [0], "expected": 1, "hidden": False},
        ],
        "code": ("def factorial(n):\n"
                 "    if n <= 1:\n"
                 "        return 1\n"
                 "    n * factorial(n - 1)\n"),
        "signature": "Recursive multiplication not returned — frames return None.",
    },
    {
        "id": "REC-03-a", "concept": "recursion", "expected_misconception": "REC-03",
        "problem": ("subset_with_sum(nums, target) returns the list of numbers (in the "
                    "order chosen) that sum to target, or None if no subset does. "
                    "Example: subset_with_sum([1, 2, 3], 5) -> [2, 3]."),
        "entry_function": "subset_with_sum",
        "cases": [
            {"name": "c1", "input": [[1, 2, 3], 5], "expected": [2, 3], "hidden": False},
            {"name": "c2", "input": [[3], 3], "expected": [3], "hidden": False},
        ],
        "code": ("def subset_with_sum(nums, target, chosen=None, idx=0):\n"
                 "    if chosen is None:\n"
                 "        chosen = []\n"
                 "    if target == 0:\n"
                 "        return list(chosen)\n"
                 "    if idx >= len(nums):\n"
                 "        return None\n"
                 "    chosen.append(nums[idx])\n"
                 "    taken = subset_with_sum(nums, target - nums[idx], chosen, idx + 1)\n"
                 "    not_taken = subset_with_sum(nums, target, chosen, idx + 1)\n"
                 "    return taken if taken is not None else not_taken\n"),
        "signature": "Mutates the shared chosen list before the recursive call without a pop after it — no backtracking, so polluted state breaks later branches.",
    },
    {
        "id": "REC-03-b", "concept": "recursion", "expected_misconception": "REC-03",
        "problem": ("permutations(nums) returns all permutations of nums as lists, "
                    "choosing the first remaining element first. "
                    "Example: permutations([1, 2]) -> [[1, 2], [2, 1]]."),
        "entry_function": "permutations",
        "cases": [
            {"name": "c1", "input": [[1, 2]], "expected": [[1, 2], [2, 1]], "hidden": False},
        ],
        "code": ("def permutations(nums):\n"
                 "    results = []\n"
                 "    def walk(path, remaining):\n"
                 "        if not remaining:\n"
                 "            results.append(list(path))\n"
                 "            return\n"
                 "        for i, v in enumerate(remaining):\n"
                 "            path.append(v)\n"
                 "            walk(path, remaining[:i] + remaining[i + 1:])\n"
                 "    walk([], list(nums))\n"
                 "    return results\n"),
        "signature": "Appends to the shared path across frames without pop() after the recursive step.",
    },
    {
        "id": "REC-03-c", "concept": "recursion", "expected_misconception": "REC-03",
        "problem": ("combinations(nums, k) returns all k-length combinations of nums "
                    "preserving element order. "
                    "Example: combinations([1, 2, 3], 2) -> [[1, 2], [1, 3], [2, 3]]."),
        "entry_function": "combinations",
        "cases": [
            {"name": "c1", "input": [[1, 2, 3], 2], "expected": [[1, 2], [1, 3], [2, 3]], "hidden": False},
        ],
        "code": ("def combinations(nums, k):\n"
                 "    results = []\n"
                 "    def walk(start, path):\n"
                 "        if len(path) == k:\n"
                 "            results.append(list(path))\n"
                 "            return\n"
                 "        for i in range(start, len(nums)):\n"
                 "            path.append(nums[i])\n"
                 "            walk(i + 1, path)\n"
                 "    walk(0, [])\n"
                 "    return results\n"),
        "signature": "Shared path mutated across frames; missing backtracking pop after recursion.",
    },
    {
        "id": "REC-04-a", "concept": "recursion", "expected_misconception": "REC-04",
        "problem": ("count_leaves(tree) counts the leaves of a binary tree given as "
                    "nested tuples (value, left, right); a leaf is any non-tuple value. "
                    "Example: count_leaves((1, 2, (3, 4, 5))) -> 3."),
        "entry_function": "count_leaves",
        "cases": [
            {"name": "c1", "input": [(1, 2, (3, 4, 5))], "expected": 3, "hidden": False},
        ],
        "code": ("def count_leaves(tree):\n"
                 "    if not isinstance(tree, tuple):\n"
                 "        return 1\n"
                 "    _, left, right = tree\n"
                 "    return count_leaves(left) or count_leaves(right)\n"),
        "signature": "Merges the two branch results with `or` — treats branch outputs as one stream instead of combining them.",
    },
    {
        "id": "REC-04-b", "concept": "recursion", "expected_misconception": "REC-04",
        "problem": ("tree_sum(tree) returns the sum of all values in a binary tree "
                    "given as nested tuples (value, left, right); a leaf is any "
                    "non-tuple value. Example: tree_sum((1, 2, (3, 4, 5))) -> 15."),
        "entry_function": "tree_sum",
        "cases": [
            {"name": "c1", "input": [(1, 2, (3, 4, 5))], "expected": 15, "hidden": False},
        ],
        "code": ("def tree_sum(tree):\n"
                 "    if not isinstance(tree, tuple):\n"
                 "        return tree\n"
                 "    _, left, right = tree\n"
                 "    total = tree_sum(left)\n"
                 "    total = tree_sum(right)\n"
                 "    return total\n"),
        "signature": "Assumes both branch sub-results flow into the same total 'simultaneously' — the second assignment overwrites the first.",
    },
    {
        "id": "REC-04-c", "concept": "recursion", "expected_misconception": "REC-04",
        "problem": ("inorder(tree) returns the in-order traversal of a binary tree "
                    "given as nested tuples (value, left, right); a leaf is any "
                    "non-tuple value. Example: inorder((1, 2, (3, 4, 5))) -> [2, 1, 4, 3, 5]."),
        "entry_function": "inorder",
        "cases": [
            {"name": "c1", "input": [(1, 2, (3, 4, 5))], "expected": [2, 1, 4, 3, 5], "hidden": False},
        ],
        "code": ("def inorder(tree, out=None):\n"
                 "    if out is None:\n"
                 "        out = []\n"
                 "    if not isinstance(tree, tuple):\n"
                 "        out.append(tree)\n"
                 "        return out\n"
                 "    _, left, right = tree\n"
                 "    inorder(right, out)\n"
                 "    out.append(tree[0])\n"
                 "    inorder(left, out)\n"
                 "    return out\n"),
        "signature": "Visits the right branch before the left — treats branch order as irrelevant to the accumulated output.",
    },
    {
        "id": "REC-05-a", "concept": "recursion", "expected_misconception": "REC-05",
        "problem": ("Compute base raised to a non-negative integer exponent using "
                    "recursion. Implement power(base, exp) where exp >= 0. "
                    "Example: power(2, 10) -> 1024, power(5, 0) -> 1."),
        "entry_function": "power",
        "cases": [
            {"name": "c1", "input": [2, 3], "expected": 8, "hidden": False},
            {"name": "c2", "input": [5, 0], "expected": 1, "hidden": False},
        ],
        "code": ("def power(base, exp, acc=1):\n"
                 "    if exp == 0:\n"
                 "        return 1\n"
                 "    return power(base, exp - 1, acc * base)\n"),
        "signature": "Base case forgets to return the accumulated value (returns 1 instead of acc).",
    },
    {
        "id": "REC-05-b", "concept": "recursion", "expected_misconception": "REC-05",
        "problem": ("total(n) returns the sum 1 + 2 + ... + n using recursion with an "
                    "accumulator. Implement total(n). Example: total(4) -> 10, total(0) -> 0."),
        "entry_function": "total",
        "cases": [
            {"name": "c1", "input": [4], "expected": 10, "hidden": False},
            {"name": "c2", "input": [0], "expected": 0, "hidden": False},
        ],
        "code": ("def total(n, acc=0):\n"
                 "    if n == 0:\n"
                 "        return 0\n"
                 "    return total(n - 1, acc + n)\n"),
        "signature": "Accumulated sum dropped at the base case — returns 0 instead of acc.",
    },
    {
        "id": "REC-05-c", "concept": "recursion", "expected_misconception": "REC-05",
        "problem": ("Compute base raised to a non-negative integer exponent using "
                    "recursion. Implement power(base, exp) where exp >= 0. "
                    "Example: power(2, 10) -> 1024, power(5, 0) -> 1."),
        "entry_function": "power",
        "cases": [
            {"name": "c1", "input": [2, 3], "expected": 8, "hidden": False},
            {"name": "c2", "input": [5, 0], "expected": 1, "hidden": False},
        ],
        "code": ("def power(base, exp, acc=1):\n"
                 "    if exp == 0:\n"
                 "        return acc\n"
                 "    power(base, exp - 1, acc * base)\n"),
        "signature": "Recursive branch never returns the accumulated chain — top call evaluates to None.",
    },
    {
        "id": "NONE-a", "concept": "recursion", "expected_misconception": "NONE",
        "problem": ("Compute base raised to a non-negative integer exponent using "
                    "recursion. Implement power(base, exp) where exp >= 0. "
                    "Example: power(2, 10) -> 1024, power(5, 0) -> 1."),
        "entry_function": "power",
        "cases": [
            {"name": "c1", "input": [2, 3], "expected": 8, "hidden": False},
            {"name": "c2", "input": [5, 0], "expected": 1, "hidden": False},
        ],
        "code": ("def power(base, exp):\n"
                 "    if exp == 0:\n"
                 "        return 1\n"
                 "    return base * power(base, exp - 1)\n"),
        "signature": "Correct reference implementation.",
    },
    {
        "id": "NONE-b", "concept": "sorting", "expected_misconception": "NONE",
        "problem": ("Sort a list of integers in ascending order and return the sorted "
                    "list. Implement sort_list(nums). Example: [3, 1, 2] -> [1, 2, 3]."),
        "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[2, 2, 1]], "expected": [1, 2, 2], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    nums = list(nums)\n"
                 "    n = len(nums)\n"
                 "    for i in range(n - 1):\n"
                 "        swapped = False\n"
                 "        for j in range(n - 1 - i):\n"
                 "            if nums[j] > nums[j + 1]:\n"
                 "                nums[j], nums[j + 1] = nums[j + 1], nums[j]\n"
                 "                swapped = True\n"
                 "        if not swapped:\n"
                 "            break\n"
                 "    return nums\n"),
        "signature": "Correct reference implementation.",
    },
    {
        "id": "NONE-c", "concept": "arrays", "expected_misconception": "NONE",
        "problem": ("Check whether a string is a palindrome using two pointers moving "
                    "from both ends. Implement is_palindrome(s). "
                    "Example: 'level' -> True, 'test' -> False."),
        "entry_function": "is_palindrome",
        "cases": [
            {"name": "c1", "input": ["level"], "expected": True, "hidden": False},
            {"name": "c2", "input": ["test"], "expected": False, "hidden": False},
        ],
        "code": ("def is_palindrome(s):\n"
                 "    i, j = 0, len(s) - 1\n"
                 "    while i < j:\n"
                 "        if s[i] != s[j]:\n"
                 "            return False\n"
                 "        i += 1\n"
                 "        j -= 1\n"
                 "    return True\n"),
        "signature": "Correct reference implementation.",
    },
]

# -------------------------------------------------------------- SORT family
SORT_PROBLEM = ("Sort a list of integers in ascending order and return the sorted "
                "list. Implement sort_list(nums). Example: [3, 1, 2] -> [1, 2, 3].")
SORT_CASES = [
    {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
    {"name": "c2", "input": [[5, 4, 3, 2, 1]], "expected": [1, 2, 3, 4, 5], "hidden": False},
    {"name": "c3", "input": [[2, 2, 1]], "expected": [1, 2, 2], "hidden": False},
    {"name": "c4", "input": [[5, 1, 4, 2, 3]], "expected": [1, 2, 3, 4, 5], "hidden": False},
    {"name": "c5", "input": [[1, 9, 2, 3, 4]], "expected": [1, 2, 3, 4, 9], "hidden": False},
    {"name": "c6", "input": [[2, 3, 1, 0]], "expected": [0, 1, 2, 3], "hidden": False},
]

CASES += [
    {
        "id": "SORT-01-a", "concept": "sorting", "expected_misconception": "SORT-01",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        pivot = arr[(lo + hi) // 2]\n"
                 "        i, j = lo, hi\n"
                 "        while i <= j:\n"
                 "            while arr[i] < pivot:\n"
                 "                i += 1\n"
                 "            while arr[j] > pivot:\n"
                 "                j -= 1\n"
                 "            if i <= j:\n"
                 "                arr[i], arr[j] = arr[j], arr[i]\n"
                 "        qs(lo, j)\n"
                 "        qs(i, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Partition pointers swapped without advancing (i/j never step past each other) — boundary confusion causes an endless loop.",
    },
    {
        "id": "SORT-01-b", "concept": "sorting", "expected_misconception": "SORT-01",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def part(lo, hi):\n"
                 "        pivot = arr[hi]\n"
                 "        i = lo - 1\n"
                 "        for j in range(lo, hi):\n"
                 "            if arr[j] <= pivot:\n"
                 "                i += 1\n"
                 "                arr[i], arr[j] = arr[j], arr[i]\n"
                 "        arr[i + 1], arr[hi] = arr[hi], arr[i + 1]\n"
                 "        return i + 1\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        p = part(lo, hi)\n"
                 "        qs(lo, p)\n"
                 "        qs(p, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Recursion boundaries not stepped past the pivot (qs(lo,p), qs(p,hi)) — infinite recursion on identical sub-ranges.",
    },
    {
        "id": "SORT-01-c", "concept": "sorting", "expected_misconception": "SORT-01",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def part(lo, hi):\n"
                 "        pivot = arr[hi]\n"
                 "        i = lo\n"
                 "        for j in range(lo, hi):\n"
                 "            if arr[j] < pivot:\n"
                 "                arr[i], arr[j] = arr[j], arr[i]\n"
                 "                i += 1\n"
                 "        return i\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        p = part(lo, hi)\n"
                 "        qs(lo, p - 1)\n"
                 "        qs(p + 1, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Pivot never placed back into its partition slot — boundary scheme incomplete.",
    },
    {
        "id": "SORT-02-a", "concept": "sorting", "expected_misconception": "SORT-02",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    n = len(arr)\n"
                 "    for i in range(n - 1):\n"
                 "        for j in range(n - 1 - i):\n"
                 "            if arr[j] > arr[j + 1]:\n"
                 "                arr[j] = arr[j + 1]\n"
                 "    return arr\n"),
        "signature": "Direct assignment instead of swap — arr[j] destroyed, values lost.",
    },
    {
        "id": "SORT-02-b", "concept": "sorting", "expected_misconception": "SORT-02",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    n = len(arr)\n"
                 "    for i in range(n):\n"
                 "        m = i\n"
                 "        for k in range(i + 1, n):\n"
                 "            if arr[k] < arr[m]:\n"
                 "                m = k\n"
                 "        arr[i] = arr[m]\n"
                 "    return arr\n"),
        "signature": "Selection step overwrites arr[i] instead of swapping — original value destroyed.",
    },
    {
        "id": "SORT-02-c", "concept": "sorting", "expected_misconception": "SORT-02",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    def merge(a, b):\n"
                 "        out = []\n"
                 "        i = j = 0\n"
                 "        while i < len(a) and j < len(b):\n"
                 "            if a[i] <= b[j]:\n"
                 "                out.append(a[i])\n"
                 "                i += 1\n"
                 "            else:\n"
                 "                out.append(a[i])\n"
                 "                j += 1\n"
                 "        out.extend(a[i:])\n"
                 "        out.extend(b[j:])\n"
                 "        return out\n"
                 "    def ms(arr):\n"
                 "        if len(arr) <= 1:\n"
                 "            return arr\n"
                 "        mid = len(arr) // 2\n"
                 "        return merge(ms(arr[:mid]), ms(arr[mid:]))\n"
                 "    return ms(list(nums))\n"),
        "signature": "Merge writes a[i] while advancing j — overwrites the slot's intended value, losing b[j].",
    },
    {
        "id": "SORT-03-a", "concept": "sorting", "expected_misconception": "SORT-03",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    n = len(arr)\n"
                 "    for i in range(n):\n"
                 "        m = i\n"
                 "        for k in range(0, n):\n"
                 "            if arr[k] < arr[m]:\n"
                 "                m = k\n"
                 "        arr[i], arr[m] = arr[m], arr[i]\n"
                 "    return arr\n"),
        "signature": "Inner scan re-traverses the whole array every pass (no shrinking boundary) — re-selects already-placed elements.",
    },
    {
        "id": "SORT-03-b", "concept": "sorting", "expected_misconception": "SORT-03",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    n = len(arr)\n"
                 "    for i in range(n - 1):\n"
                 "        for j in range(n):\n"
                 "            if arr[j] > arr[j + 1]:\n"
                 "                arr[j], arr[j + 1] = arr[j + 1], arr[j]\n"
                 "    return arr\n"),
        "signature": "Inner loop never shrinks and walks past the array end — boundary traversal confusion (IndexError).",
    },
    {
        "id": "SORT-03-c", "concept": "sorting", "expected_misconception": "SORT-03",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    n = len(arr)\n"
                 "    for i in range(n - 1):\n"
                 "        for j in range(n - 1 - i, n):\n"
                 "            if arr[j] > arr[j + 1]:\n"
                 "                arr[j], arr[j + 1] = arr[j + 1], arr[j]\n"
                 "    return arr\n"),
        "signature": "Shrinks the scan from the WRONG end (starts at the already-sorted tail) — early pairs never compared.",
    },
    {
        "id": "SORT-04-a", "concept": "sorting", "expected_misconception": "SORT-04",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def ms(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        mid = (lo + hi) // 2\n"
                 "        ms(lo, mid)\n"
                 "        ms(mid + 1, hi)\n"
                 "        i, j = lo, mid + 1\n"
                 "        while i <= mid and j <= hi:\n"
                 "            if arr[i] <= arr[j]:\n"
                 "                i += 1\n"
                 "            else:\n"
                 "                arr[i], arr[j] = arr[j], arr[i]\n"
                 "                j += 1\n"
                 "    ms(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Attempts to merge in place by naive element exchanges without a buffer — left half never re-merged, order corrupted.",
    },
    {
        "id": "SORT-04-b", "concept": "sorting", "expected_misconception": "SORT-04",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def ms(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        mid = (lo + hi) // 2\n"
                 "        ms(lo, mid)\n"
                 "        ms(mid + 1, hi)\n"
                 "        temp = sorted(arr[lo:hi + 1])\n"
                 "        arr[lo:hi] = temp\n"
                 "    ms(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Merged slice copied back to the wrong offsets (arr[lo:hi] instead of arr[lo:hi+1]).",
    },
    {
        "id": "SORT-04-c", "concept": "sorting", "expected_misconception": "SORT-04",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    def ms(a):\n"
                 "        if len(a) <= 1:\n"
                 "            return a\n"
                 "        mid = len(a) // 2\n"
                 "        left, right = ms(a[:mid]), ms(a[mid:])\n"
                 "        merged = []\n"
                 "        i = j = 0\n"
                 "        while i < len(left) and j < len(right):\n"
                 "            if left[i] <= right[j]:\n"
                 "                merged.append(left[i])\n"
                 "                i += 1\n"
                 "            else:\n"
                 "                merged.append(right[j])\n"
                 "                j += 1\n"
                 "        while i < len(left):\n"
                 "            merged.append(left[i])\n"
                 "            i += 1\n"
                 "        return merged\n"
                 "    return ms(list(nums))\n"),
        "signature": "Merge drops the remaining right-half tail (missing copy-back segment).",
    },
    {
        "id": "SORT-05-a", "concept": "sorting", "expected_misconception": "SORT-05",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        pivot_idx = hi\n"
                 "        for j in range(lo, hi):\n"
                 "            if arr[j] < arr[pivot_idx]:\n"
                 "                arr[pivot_idx], arr[j] = arr[j], arr[pivot_idx]\n"
                 "        qs(lo, pivot_idx - 1)\n"
                 "        qs(pivot_idx + 1, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Pivot slot swapped directly during the scan while arr[pivot_idx] keeps being referenced — comparisons run against a moved pivot.",
    },
    {
        "id": "SORT-05-b", "concept": "sorting", "expected_misconception": "SORT-05",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        pivot_idx = (lo + hi) // 2\n"
                 "        i, j = lo, hi\n"
                 "        while i <= j:\n"
                 "            while arr[i] < arr[pivot_idx]:\n"
                 "                i += 1\n"
                 "            while arr[j] > arr[pivot_idx]:\n"
                 "                j -= 1\n"
                 "            if i <= j:\n"
                 "                arr[i], arr[j] = arr[j], arr[i]\n"
                 "                i += 1\n"
                 "                j -= 1\n"
                 "        qs(lo, j)\n"
                 "        qs(i, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Pivot referenced by a slot index that swaps silently move — scans read a stale pivot element.",
    },
    {
        "id": "SORT-05-c", "concept": "sorting", "expected_misconception": "SORT-05",
        "problem": SORT_PROBLEM, "entry_function": "sort_list", "cases": SORT_CASES,
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        arr[lo], arr[(lo + hi) // 2] = arr[(lo + hi) // 2], arr[lo]\n"
                 "        pivot_idx = lo\n"
                 "        i, j = lo, hi\n"
                 "        while i < j:\n"
                 "            while i < j and arr[i] <= arr[pivot_idx]:\n"
                 "                i += 1\n"
                 "            while i < j and arr[j] >= arr[pivot_idx]:\n"
                 "                j -= 1\n"
                 "            if i < j:\n"
                 "                arr[i], arr[j] = arr[j], arr[i]\n"
                 "        arr[lo], arr[j] = arr[j], arr[lo]\n"
                 "        qs(lo, j - 1)\n"
                 "        qs(j + 1, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Pivot slot (arr[pivot_idx]) still referenced after the scan swaps move its value away.",
    },
]

# -------------------------------------------------------------- ARR family
PAL_PROBLEM = ("Check whether a string is a palindrome using two pointers moving "
               "from both ends towards the middle. Implement is_palindrome(s). "
               "Example: 'level' -> True, 'test' -> False.")
PAIR_PROBLEM = ("On a sorted list, pair_sum(nums, target) returns the indices [i, j] "
                "(i < j) of the first pair, scanning from the ends inward, whose "
                "values sum to target, or None. "
                "Example: pair_sum([1, 3, 5, 7], 8) -> [0, 3].")

CASES += [
    {
        "id": "ARR-01-a", "concept": "arrays", "expected_misconception": "ARR-01",
        "problem": PAL_PROBLEM, "entry_function": "is_palindrome",
        "cases": [
            {"name": "c1", "input": ["level"], "expected": True, "hidden": False},
            {"name": "c2", "input": ["  "], "expected": True, "hidden": False},
            {"name": "c3", "input": ["test"], "expected": False, "hidden": False},
        ],
        "code": ("def is_palindrome(s):\n"
                 "    i, j = 0, len(s) - 1\n"
                 "    while i < j:\n"
                 "        if s[i] != s[j]:\n"
                 "            return False\n"
                 "        while s[i] == ' ':\n"
                 "            i += 1\n"
                 "        while s[j] == ' ':\n"
                 "            j -= 1\n"
                 "        i += 1\n"
                 "        j -= 1\n"
                 "    return True\n"),
        "signature": "Inner pointer loops lack the left < right crossing check — pointers run off the string (IndexError).",
    },
    {
        "id": "ARR-01-b", "concept": "arrays", "expected_misconception": "ARR-01",
        "problem": PAIR_PROBLEM, "entry_function": "pair_sum",
        "cases": [
            {"name": "c1", "input": [[1, 2, 5, 5, 5], 11], "expected": None, "hidden": False},
            {"name": "c2", "input": [[1, 3, 5, 7], 8], "expected": [0, 3], "hidden": False},
        ],
        "code": ("def pair_sum(nums, target):\n"
                 "    left, right = 0, len(nums) - 1\n"
                 "    while left < right:\n"
                 "        s = nums[left] + nums[right]\n"
                 "        if s == target:\n"
                 "            return [left, right]\n"
                 "        if s < target:\n"
                 "            left += 1\n"
                 "            while nums[left] == nums[left - 1]:\n"
                 "                left += 1\n"
                 "        else:\n"
                 "            right -= 1\n"
                 "            while nums[right] == nums[right + 1]:\n"
                 "                right -= 1\n"
                 "    return None\n"),
        "signature": "Dedup skip-loops advance pointers without re-checking left < right — index runs out of bounds.",
    },
    {
        "id": "ARR-01-c", "concept": "arrays", "expected_misconception": "ARR-01",
        "problem": PAL_PROBLEM, "entry_function": "is_palindrome",
        "cases": [
            {"name": "c1", "input": ["abca"], "expected": False, "hidden": False},
            {"name": "c2", "input": ["abcd"], "expected": False, "hidden": False},
            {"name": "c3", "input": ["level"], "expected": True, "hidden": False},
        ],
        "code": ("def is_palindrome(s):\n"
                 "    i, j = 0, len(s) - 1\n"
                 "    while i < j:\n"
                 "        if s[i] != s[j]:\n"
                 "            i += 1\n"
                 "            while s[i] != s[j]:\n"
                 "                i += 1\n"
                 "        i += 1\n"
                 "        j -= 1\n"
                 "    return True\n"),
        "signature": "Nested character-scan loop has no i < j guard — pointers cross unchecked.",
    },
    {
        "id": "ARR-02-a", "concept": "arrays", "expected_misconception": "ARR-02",
        "problem": PAL_PROBLEM, "entry_function": "is_palindrome",
        "cases": [
            {"name": "c1", "input": ["level"], "expected": True, "hidden": False},
            {"name": "c2", "input": ["aba"], "expected": True, "hidden": False},
            {"name": "c3", "input": ["test"], "expected": False, "hidden": False},
        ],
        "code": ("def is_palindrome(s):\n"
                 "    i, j = 0, len(s) - 1\n"
                 "    while i < j:\n"
                 "        if s[i] != j:\n"
                 "            return False\n"
                 "        i += 1\n"
                 "        j -= 1\n"
                 "    return True\n"),
        "signature": "Compares the character s[i] against the bare index j — index and value conflated.",
    },
    {
        "id": "ARR-02-b", "concept": "arrays", "expected_misconception": "ARR-02",
        "problem": PAIR_PROBLEM, "entry_function": "pair_sum",
        "cases": [
            {"name": "c1", "input": [[2, 7, 11, 15], 9], "expected": [0, 1], "hidden": False},
            {"name": "c2", "input": [[1, 3, 5, 7], 8], "expected": [0, 3], "hidden": False},
        ],
        "code": ("def pair_sum(nums, target):\n"
                 "    seen = {}\n"
                 "    for i, v in enumerate(nums):\n"
                 "        need = target - v\n"
                 "        if need in seen:\n"
                 "            return [seen[need], i]\n"
                 "        seen[i] = v\n"
                 "    return None\n"),
        "signature": "Hash keyed by INDEX (seen[i] = v) instead of by value — index/value conflation.",
    },
    {
        "id": "ARR-02-c", "concept": "arrays", "expected_misconception": "ARR-02",
        "problem": PAIR_PROBLEM, "entry_function": "pair_sum",
        "cases": [
            {"name": "c1", "input": [[1, 3, 5, 7], 8], "expected": [0, 3], "hidden": False},
            {"name": "c2", "input": [[2, 4, 6, 8], 10], "expected": [1, 3], "hidden": False},
        ],
        "code": ("def pair_sum(nums, target):\n"
                 "    left, right = 0, len(nums) - 1\n"
                 "    while left < right:\n"
                 "        s = nums[left] + nums[right]\n"
                 "        if s == target:\n"
                 "            return [nums[left], nums[right]]\n"
                 "        if s < target:\n"
                 "            left += 1\n"
                 "        else:\n"
                 "            right -= 1\n"
                 "    return None\n"),
        "signature": "Returns the VALUES where indices were requested — index and value roles swapped.",
    },
    {
        "id": "ARR-03-a", "concept": "arrays", "expected_misconception": "ARR-03",
        "problem": PAL_PROBLEM, "entry_function": "is_palindrome",
        "cases": [
            {"name": "c1", "input": ["level"], "expected": True, "hidden": False},
            {"name": "c2", "input": ["test"], "expected": False, "hidden": False},
        ],
        "code": ("def is_palindrome(s):\n"
                 "    i, j = 0, len(s)\n"
                 "    while i < j:\n"
                 "        if s[i] != s[j]:\n"
                 "            return False\n"
                 "        i += 1\n"
                 "        j -= 1\n"
                 "    return True\n"),
        "signature": "Right pointer initialized to len(s) — exclusive bound used as inclusive (off-by-one).",
    },
    {
        "id": "ARR-03-b", "concept": "arrays", "expected_misconception": "ARR-03",
        "problem": PAIR_PROBLEM, "entry_function": "pair_sum",
        "cases": [
            {"name": "c1", "input": [[1, 3, 5, 7], 8], "expected": [0, 3], "hidden": False},
        ],
        "code": ("def pair_sum(nums, target):\n"
                 "    left, right = 0, len(nums)\n"
                 "    while left < right:\n"
                 "        s = nums[left] + nums[right]\n"
                 "        if s == target:\n"
                 "            return [left, right]\n"
                 "        if s < target:\n"
                 "            left += 1\n"
                 "        else:\n"
                 "            right -= 1\n"
                 "    return None\n"),
        "signature": "right = len(nums) — 0-indexed exclusive length used as an inclusive index (off-by-one).",
    },
    {
        "id": "ARR-03-c", "concept": "arrays", "expected_misconception": "ARR-03",
        "problem": PAIR_PROBLEM, "entry_function": "pair_sum",
        "cases": [
            {"name": "c1", "input": [[1, 2, 3, 4], 7], "expected": [2, 3], "hidden": False},
            {"name": "c2", "input": [[1, 2, 3, 4], 3], "expected": [0, 2], "hidden": False},
        ],
        "code": ("def pair_sum(nums, target):\n"
                 "    left, right = 0, len(nums) - 1\n"
                 "    while left < right:\n"
                 "        s = nums[left] + nums[right]\n"
                 "        if s == target:\n"
                 "            return [left, right]\n"
                 "        if s < target:\n"
                 "            left += 1\n"
                 "        else:\n"
                 "            right -= 1\n"
                 "        if right - left == 1:\n"
                 "            break\n"
                 "    return None\n"),
        "signature": "Window size computed as right - left (exclusive) when the window holds right - left + 1 items — stops one pair early.",
    },
    {
        "id": "ARR-04-a", "concept": "arrays", "expected_misconception": "ARR-04",
        "problem": PAIR_PROBLEM, "entry_function": "pair_sum",
        "cases": [
            {"name": "c1", "input": [[1, 2, 3, 4], 7], "expected": [2, 3], "hidden": False},
            {"name": "c2", "input": [[1, 2, 3, 4], 4], "expected": [0, 2], "hidden": False},
        ],
        "code": ("def pair_sum(nums, target):\n"
                 "    left, right = 0, len(nums) - 1\n"
                 "    while left < right:\n"
                 "        s = nums[left] + nums[right]\n"
                 "        if s == target:\n"
                 "            return [left, right]\n"
                 "        left += 1\n"
                 "        right -= 1\n"
                 "    return None\n"),
        "signature": "Both pointers moved unconditionally every iteration — valid segments skipped.",
    },
    {
        "id": "ARR-04-b", "concept": "arrays", "expected_misconception": "ARR-04",
        "problem": PAL_PROBLEM, "entry_function": "is_palindrome",
        "cases": [
            {"name": "c1", "input": ["abcda"], "expected": False, "hidden": False},
            {"name": "c2", "input": ["level"], "expected": True, "hidden": False},
        ],
        "code": ("def is_palindrome(s):\n"
                 "    i, j = 0, len(s) - 1\n"
                 "    while i < j:\n"
                 "        if s[i] != s[j]:\n"
                 "            return False\n"
                 "        i += 2\n"
                 "        j -= 2\n"
                 "    return True\n"),
        "signature": "Pointers advanced in lock-step (+2/-2) regardless of evaluation — inner comparisons skipped.",
    },
    {
        "id": "ARR-04-c", "concept": "arrays", "expected_misconception": "ARR-04",
        "problem": PAIR_PROBLEM, "entry_function": "pair_sum",
        "cases": [
            {"name": "c1", "input": [[1, 3, 5, 7], 6], "expected": [0, 2], "hidden": False},
            {"name": "c2", "input": [[1, 3, 5, 7], 8], "expected": [0, 3], "hidden": False},
        ],
        "code": ("def pair_sum(nums, target):\n"
                 "    left, right = 0, len(nums) - 1\n"
                 "    while left < right:\n"
                 "        s = nums[left] + nums[right]\n"
                 "        if s == target:\n"
                 "            return [left, right]\n"
                 "        if s < target:\n"
                 "            left += 1\n"
                 "        else:\n"
                 "            right -= 2\n"
                 "    return None\n"),
        "signature": "Asynchronous pointer stall: right jumps by 2 on the shrinking side while left crawls — segments skipped.",
    },
    {
        "id": "ARR-05-a", "concept": "arrays", "expected_misconception": "ARR-05",
        "problem": ("set_first(nums, val) replaces the first element of nums with val "
                    "in place and returns nums. "
                    "Example: set_first([1, 2, 3], 9) -> [9, 2, 3]."),
        "entry_function": "set_first",
        "cases": [
            {"name": "c1", "input": [[1, 2, 3], 9], "expected": [9, 2, 3], "hidden": False},
        ],
        "code": ("def set_first(nums, val):\n"
                 "    head = nums[:1]\n"
                 "    head[0] = val\n"
                 "    return nums\n"),
        "signature": "Mutates a slice believing it aliases the original list (it is a copy) — original unchanged.",
    },
    {
        "id": "ARR-05-b", "concept": "arrays", "expected_misconception": "ARR-05",
        "problem": ("reverse_k(nums, k) reverses the first k elements of nums in place "
                    "and returns nums. Example: reverse_k([1, 2, 3, 4], 2) -> [2, 1, 3, 4]."),
        "entry_function": "reverse_k",
        "cases": [
            {"name": "c1", "input": [[1, 2, 3, 4], 2], "expected": [2, 1, 3, 4], "hidden": False},
        ],
        "code": ("def reverse_k(nums, k):\n"
                 "    head = nums[:k]\n"
                 "    head.reverse()\n"
                 "    return nums\n"),
        "signature": "Reverses a slice copy expecting nums to change — slice/memory-reference aliasing assumption.",
    },
    {
        "id": "ARR-05-c", "concept": "arrays", "expected_misconception": "ARR-05",
        "problem": ("sort_first_two(nums) sorts the first two elements of nums in place "
                    "and returns nums. Example: sort_first_two([2, 1, 3]) -> [1, 2, 3]."),
        "entry_function": "sort_first_two",
        "cases": [
            {"name": "c1", "input": [[2, 1, 3]], "expected": [1, 2, 3], "hidden": False},
        ],
        "code": ("def sort_first_two(nums):\n"
                 "    part = nums[:2]\n"
                 "    part.sort()\n"
                 "    return nums\n"),
        "signature": "Sorts a slice assuming it is a live view of nums — the copy is mutated instead.",
    },
]

# ------------------------------------------------- Expansion wave 2 (Nov 2026)
# New cases for the six zero-F1 classes (REC-04, REC-05, SORT-01, SORT-02,
# SORT-03, SORT-05) plus three NONE controls. Original 48 cases above are
# frozen byte-identical; every snippet below was hand-traced and locally
# verified before freezing (buggy fails >= 1 suite case; NONE passes all).

DEPTH_PROBLEM = ("depth(tree) returns the depth of a binary tree given as nested "
                 "tuples (value, left, right); a leaf is a non-tuple value and "
                 "has depth 1. Example: depth((1, 2, (3, 4, 5))) -> 2.")

CASES += [
    # ---- REC-04: branch results combined incorrectly ----
    {
        "id": "REC-04-d", "concept": "recursion", "expected_misconception": "REC-04",
        "problem": ("count_leaves(tree) counts the leaves of a binary tree given as "
                    "nested tuples (value, left, right); a leaf is any non-tuple value. "
                    "Example: count_leaves((1, 2, (3, 4, 5))) -> 3."),
        "entry_function": "count_leaves",
        "cases": [
            {"name": "c1", "input": [(1, 2, (3, 4, 5))], "expected": 3, "hidden": False},
        ],
        "code": ("def count_leaves(tree):\n"
                 "    if not isinstance(tree, tuple):\n"
                 "        return 1\n"
                 "    _, left, right = tree\n"
                 "    return max(count_leaves(left), count_leaves(right))\n"),
        "signature": "Combines branch counts with max() instead of summing them — treats the branches as one stream, not two.",
    },
    {
        "id": "REC-04-e", "concept": "recursion", "expected_misconception": "REC-04",
        "problem": ("count_leaves(tree) counts the leaves of a binary tree given as "
                    "nested tuples (value, left, right); a leaf is any non-tuple value. "
                    "Example: count_leaves((1, 2, (3, 4, 5))) -> 3."),
        "entry_function": "count_leaves",
        "cases": [
            {"name": "c1", "input": [(1, 2, (3, 4, 5))], "expected": 3, "hidden": False},
        ],
        "code": ("def count_leaves(tree):\n"
                 "    if not isinstance(tree, tuple):\n"
                 "        return 1\n"
                 "    _, left, right = tree\n"
                 "    return count_leaves(left)\n"),
        "signature": "Only the left branch is recursed into — the right branch result never contributes.",
    },
    {
        "id": "REC-04-f", "concept": "recursion", "expected_misconception": "REC-04",
        "problem": DEPTH_PROBLEM,
        "entry_function": "depth",
        "cases": [
            {"name": "c1", "input": [(1, 2, (3, 4, 5))], "expected": 2, "hidden": False},
            {"name": "c2", "input": [(1, (2, 3, 4), 5)], "expected": 3, "hidden": False},
        ],
        "code": ("def depth(tree):\n"
                 "    if not isinstance(tree, tuple):\n"
                 "        return 1\n"
                 "    _, left, right = tree\n"
                 "    d1 = depth(left)\n"
                 "    d1 = depth(right)\n"
                 "    return d1 + 1\n"),
        "signature": "Second branch assignment overwrites the first — both sub-results assumed to land in the same variable.",
    },
    # ---- REC-05: accumulator mishandled ----
    {
        "id": "REC-05-d", "concept": "recursion", "expected_misconception": "REC-05",
        "problem": ("total(n) returns the sum 1 + 2 + ... + n using recursion with an "
                    "accumulator. Implement total(n). Example: total(4) -> 10, total(0) -> 0."),
        "entry_function": "total",
        "cases": [
            {"name": "c1", "input": [4], "expected": 10, "hidden": False},
            {"name": "c2", "input": [0], "expected": 0, "hidden": False},
        ],
        "code": ("def total(n, acc=0):\n"
                 "    if n == 0:\n"
                 "        return acc\n"
                 "    return total(n - 1, n)\n"),
        "signature": "Accumulator not carried into the recursive call — each frame passes only n, so acc restarts every level.",
    },
    {
        "id": "REC-05-e", "concept": "recursion", "expected_misconception": "REC-05",
        "problem": ("total(n) returns the sum 1 + 2 + ... + n using recursion with an "
                    "accumulator. Implement total(n). Example: total(4) -> 10, total(0) -> 0."),
        "entry_function": "total",
        "cases": [
            {"name": "c1", "input": [4], "expected": 10, "hidden": False},
            {"name": "c2", "input": [0], "expected": 0, "hidden": False},
        ],
        "code": ("def total(n):\n"
                 "    def walk(k, acc):\n"
                 "        if k == 0:\n"
                 "            return 0\n"
                 "        return walk(k - 1, acc + k)\n"
                 "    return walk(n, 0)\n"),
        "signature": "Nested helper accumulates correctly but its base case returns a literal 0 instead of acc.",
    },
    {
        "id": "REC-05-f", "concept": "recursion", "expected_misconception": "REC-05",
        "problem": ("total(n) returns the sum 1 + 2 + ... + n using recursion with an "
                    "accumulator. Implement total(n). Example: total(4) -> 10, total(0) -> 0."),
        "entry_function": "total",
        "cases": [
            {"name": "c1", "input": [4], "expected": 10, "hidden": False},
            {"name": "c2", "input": [0], "expected": 0, "hidden": False},
        ],
        "code": ("def total(n, acc=0):\n"
                 "    if n == 0:\n"
                 "        return acc\n"
                 "    total(n - 1, acc + n)\n"
                 "    return acc\n"),
        "signature": "Recursive call made but its value discarded — returns the stale local acc instead of the deeper frame's result.",
    },
    # ---- SORT-01: quicksort terminates but leaves the array unsorted ----
    {
        "id": "SORT-01-d", "concept": "sorting", "expected_misconception": "SORT-01",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[5, 1, 4, 2, 3]], "expected": [1, 2, 3, 4, 5], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        pivot = arr[hi]\n"
                 "        i = lo\n"
                 "        for j in range(lo, hi):\n"
                 "            if arr[j] < pivot:\n"
                 "                arr[i], arr[j] = arr[j], arr[i]\n"
                 "                i += 1\n"
                 "        arr[i], arr[hi] = arr[hi], arr[i]\n"
                 "        qs(lo, i - 1)\n"
                 "        qs(i + 2, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Right recursion starts two slots past the pivot (qs(i + 2, hi)) — the slot after the pivot is skipped, terminating unsorted.",
    },
    {
        "id": "SORT-01-e", "concept": "sorting", "expected_misconception": "SORT-01",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[5]], "expected": [5], "hidden": False},
            {"name": "c2", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        pivot = arr[hi]\n"
                 "        i = lo\n"
                 "        for j in range(lo, hi):\n"
                 "            if arr[j] < pivot:\n"
                 "                arr[i], arr[j] = arr[j], arr[i]\n"
                 "                i += 1\n"
                 "        arr[lo], arr[hi] = arr[hi], arr[lo]\n"
                 "        qs(lo, i - 1)\n"
                 "        qs(i + 1, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Pivot placed back with the WRONG swap slot (arr[lo] with arr[hi] instead of arr[i] with arr[hi]) — recursion bounds no longer match the placed pivot.",
    },
    {
        "id": "SORT-01-f", "concept": "sorting", "expected_misconception": "SORT-01",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[4, 1, 3, 0, 2]], "expected": [0, 1, 2, 3, 4], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        pivot = arr[hi]\n"
                 "        i = lo\n"
                 "        for j in range(lo, hi):\n"
                 "            if arr[j] < pivot:\n"
                 "                arr[i], arr[j] = arr[j], arr[i]\n"
                 "                i += 1\n"
                 "        arr[i], arr[hi] = arr[hi], arr[i]\n"
                 "        qs(lo, i - 2)\n"
                 "        qs(i + 1, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Left recursion ends two slots before the pivot (qs(lo, i - 2)) — the slot before the pivot is skipped, terminating unsorted.",
    },
    # ---- SORT-02: assignment destroys a value that a swap would keep ----
    {
        "id": "SORT-02-d", "concept": "sorting", "expected_misconception": "SORT-02",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[1, 2, 3]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c3", "input": [[5]], "expected": [5], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    for i in range(1, len(arr)):\n"
                 "        j = i\n"
                 "        while j > 0 and arr[j - 1] > arr[j]:\n"
                 "            arr[j] = arr[j - 1]\n"
                 "            j -= 1\n"
                 "    return arr\n"),
        "signature": "Insertion shift overwrites without holding the key — arr[j] destroyed before it can be re-placed.",
    },
    {
        "id": "SORT-02-e", "concept": "sorting", "expected_misconception": "SORT-02",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[1, 2, 3]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c3", "input": [[5]], "expected": [5], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        pivot = arr[hi]\n"
                 "        i = lo\n"
                 "        for j in range(lo, hi):\n"
                 "            if arr[j] < pivot:\n"
                 "                arr[i] = arr[j]\n"
                 "                i += 1\n"
                 "        arr[i] = pivot\n"
                 "        qs(lo, i - 1)\n"
                 "        qs(i + 1, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Partition overwrites arr[i] with arr[j] instead of swapping — the displaced value is destroyed.",
    },
    {
        "id": "SORT-02-f", "concept": "sorting", "expected_misconception": "SORT-02",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[1, 2, 3]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c3", "input": [[7]], "expected": [7], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    n = len(arr)\n"
                 "    for i in range(n - 1):\n"
                 "        for j in range(n - 1 - i):\n"
                 "            if arr[j] > arr[j + 1]:\n"
                 "                arr[j + 1] = arr[j]\n"
                 "    return arr\n"),
        "signature": "Bubble half-swap overwrites arr[j + 1] with arr[j] — the smaller value is destroyed instead of exchanged.",
    },
    # ---- SORT-03: scan-window / boundary confusion ----
    {
        "id": "SORT-03-d", "concept": "sorting", "expected_misconception": "SORT-03",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[1, 2, 3]], "expected": [1, 2, 3], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    n = len(arr)\n"
                 "    for i in range(n - 1, 0):\n"
                 "        for j in range(n - 1 - i):\n"
                 "            if arr[j] > arr[j + 1]:\n"
                 "                arr[j], arr[j + 1] = arr[j + 1], arr[j]\n"
                 "    return arr\n"),
        "signature": "Outer loop bounds inverted — range(n - 1, 0) is empty, so the sort never runs.",
    },
    {
        "id": "SORT-03-e", "concept": "sorting", "expected_misconception": "SORT-03",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[1, 2, 3]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c3", "input": [[5, 4, 3, 2, 1]], "expected": [1, 2, 3, 4, 5], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    n = len(arr)\n"
                 "    for i in range(n - 1):\n"
                 "        for j in range(i, n - 1):\n"
                 "            if arr[j] > arr[j + 1]:\n"
                 "                arr[j], arr[j + 1] = arr[j + 1], arr[j]\n"
                 "    return arr\n"),
        "signature": "Inner scan window shrinks from the LEFT (starts at j = i) instead of the right — early pairs drop out of every pass.",
    },
    {
        "id": "SORT-03-f", "concept": "sorting", "expected_misconception": "SORT-03",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[1, 2, 3]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c3", "input": [[5]], "expected": [5], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    n = len(arr)\n"
                 "    for i in range(n):\n"
                 "        m = i\n"
                 "        for k in range(0, n - i):\n"
                 "            if arr[k] < arr[m]:\n"
                 "                m = k\n"
                 "        arr[i], arr[m] = arr[m], arr[i]\n"
                 "    return arr\n"),
        "signature": "Selection scan window shrinks from the right (range(0, n - i)) while slots fill from the left — the scan keeps re-touching the sorted prefix.",
    },
    # ---- SORT-05: pivot slot referenced while swaps move it ----
    {
        "id": "SORT-05-d", "concept": "sorting", "expected_misconception": "SORT-05",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[5, 4, 3, 2, 1]], "expected": [1, 2, 3, 4, 5], "hidden": False},
            {"name": "c3", "input": [[1, 2]], "expected": [1, 2], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        pivot_idx = hi\n"
                 "        for j in range(lo, hi):\n"
                 "            if arr[j] < arr[pivot_idx]:\n"
                 "                arr[j], arr[pivot_idx] = arr[pivot_idx], arr[j]\n"
                 "                pivot_idx = j\n"
                 "        qs(lo, pivot_idx - 1)\n"
                 "        qs(pivot_idx + 1, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Pivot index chases the swap target (pivot_idx = j after every swap) — the pivot wanders through the array and partitions corrupt.",
    },
    {
        "id": "SORT-05-e", "concept": "sorting", "expected_misconception": "SORT-05",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[2, 1, 3]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c3", "input": [[1, 2, 3]], "expected": [1, 2, 3], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        pivot_idx = (lo + hi) // 2\n"
                 "        for j in range(lo, hi + 1):\n"
                 "            if j != pivot_idx and arr[j] < arr[pivot_idx]:\n"
                 "                arr[j], arr[pivot_idx] = arr[pivot_idx], arr[j]\n"
                 "                pivot_idx = j\n"
                 "        qs(lo, pivot_idx - 1)\n"
                 "        qs(pivot_idx + 1, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Mid-slot pivot index follows each swap (pivot_idx = j) while later comparisons still dereference arr[pivot_idx] — the pivot drifts mid-scan.",
    },
    {
        "id": "SORT-05-f", "concept": "sorting", "expected_misconception": "SORT-05",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 4, 2, 1]], "expected": [1, 2, 3, 4], "hidden": False},
            {"name": "c2", "input": [[1, 4, 5, 3, 2]], "expected": [1, 2, 3, 4, 5], "hidden": False},
            {"name": "c3", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        pivot_idx = (lo + hi) // 2\n"
                 "        i, j = lo, hi\n"
                 "        while i <= j:\n"
                 "            while i <= j and arr[i] < arr[pivot_idx]:\n"
                 "                i += 1\n"
                 "            while i <= j and arr[j] > arr[pivot_idx]:\n"
                 "                j -= 1\n"
                 "            if i <= j:\n"
                 "                arr[i], arr[j] = arr[j], arr[i]\n"
                 "                i += 1\n"
                 "                j -= 1\n"
                 "        qs(lo, j)\n"
                 "        qs(i, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Two-pointer scans dereference arr[pivot_idx] while the pointer swaps move that slot's value — pivot reads go stale mid-partition.",
    },
    # ---- NONE controls ----
    {
        "id": "NONE-d", "concept": "sorting", "expected_misconception": "NONE",
        "problem": SORT_PROBLEM, "entry_function": "sort_list",
        "cases": [
            {"name": "c1", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False},
            {"name": "c2", "input": [[5, 4, 3, 2, 1]], "expected": [1, 2, 3, 4, 5], "hidden": False},
            {"name": "c3", "input": [[2, 2, 1]], "expected": [1, 2, 2], "hidden": False},
            {"name": "c4", "input": [[5]], "expected": [5], "hidden": False},
            {"name": "c5", "input": [[1, 2]], "expected": [1, 2], "hidden": False},
        ],
        "code": ("def sort_list(nums):\n"
                 "    arr = list(nums)\n"
                 "    def part(lo, hi):\n"
                 "        pivot = arr[hi]\n"
                 "        i = lo\n"
                 "        for j in range(lo, hi):\n"
                 "            if arr[j] < pivot:\n"
                 "                arr[i], arr[j] = arr[j], arr[i]\n"
                 "                i += 1\n"
                 "        arr[i], arr[hi] = arr[hi], arr[i]\n"
                 "        return i\n"
                 "    def qs(lo, hi):\n"
                 "        if lo >= hi:\n"
                 "            return\n"
                 "        p = part(lo, hi)\n"
                 "        qs(lo, p - 1)\n"
                 "        qs(p + 1, hi)\n"
                 "    qs(0, len(arr) - 1)\n"
                 "    return arr\n"),
        "signature": "Correct reference implementation (Lomuto quicksort).",
    },
    {
        "id": "NONE-e", "concept": "arrays", "expected_misconception": "NONE",
        "problem": PAIR_PROBLEM, "entry_function": "pair_sum",
        "cases": [
            {"name": "c1", "input": [[1, 3, 5, 7], 8], "expected": [0, 3], "hidden": False},
            {"name": "c2", "input": [[2, 7, 11, 15], 9], "expected": [0, 1], "hidden": False},
        ],
        "code": ("def pair_sum(nums, target):\n"
                 "    left, right = 0, len(nums) - 1\n"
                 "    while left < right:\n"
                 "        s = nums[left] + nums[right]\n"
                 "        if s == target:\n"
                 "            return [left, right]\n"
                 "        if s < target:\n"
                 "            left += 1\n"
                 "        else:\n"
                 "            right -= 1\n"
                 "    return None\n"),
        "signature": "Correct reference implementation.",
    },
    {
        "id": "NONE-f", "concept": "recursion", "expected_misconception": "NONE",
        "problem": ("total(n) returns the sum 1 + 2 + ... + n using recursion with an "
                    "accumulator. Implement total(n). Example: total(4) -> 10, total(0) -> 0."),
        "entry_function": "total",
        "cases": [
            {"name": "c1", "input": [4], "expected": 10, "hidden": False},
            {"name": "c2", "input": [0], "expected": 0, "hidden": False},
        ],
        "code": ("def total(n, acc=0):\n"
                 "    if n == 0:\n"
                 "        return acc\n"
                 "    return total(n - 1, acc + n)\n"),
        "signature": "Correct reference implementation (accumulator carried and returned).",
    },
]
