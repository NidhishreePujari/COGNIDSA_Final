# Frozen golden traces for Metric 10 (Trace Accuracy).
#
# Each program was executed BY HAND and the milestone variable states were
# written down BEFORE running the tracer. Milestones are compared as
# *variable states* (via the tracer's own _safe_value formatting), never by
# line numbers — the metric asks "does the tracer show the state a human
# would?", not "does it number lines the same way".
#
# Matching rule: a milestone matches if SOME trace step
#   - has the milestone's `code` substring in its step code, AND
#   - its variables dict contains every milestone variable with the exact
#     same formatted value (extra locals in the step are fine).

PROGRAMS = [
    {
        "id": "TR-01",
        "title": "Accumulator loop",
        "code": (
            "total = 0\n"
            "for x in [1, 2, 3]:\n"
            "    total = total + x\n"
            "print(total)\n"
        ),
        "milestones": [
            {"description": "before the loop, total is 0",
             "code_contains": "for x in [1, 2, 3]",
             "variables": {"total": 0}},
            {"description": "entering iteration 2 with total=1 (the post-iteration-1 state)",
             "code_contains": "total = total + x",
             "variables": {"x": 2, "total": 1}},
            {"description": "final total is 6",
             "code_contains": "print(total)",
             "variables": {"total": 6}},
        ],
    },
    {
        "id": "TR-02",
        "title": "Recursive factorial across frames",
        "code": (
            "def fact(n):\n"
            "    if n <= 1:\n"
            "        return 1\n"
            "    return n * fact(n - 1)\n"
            "result = fact(3)\n"
            "print(result)\n"
        ),
        "milestones": [
            {"description": "outer frame sees n=3",
             "code_contains": "return n * fact(n - 1)",
             "variables": {"n": 3}},
            {"description": "base-case frame sees n=1",
             "code_contains": "if n <= 1:",
             "variables": {"n": 1}},
            {"description": "module scope ends with result=6",
             "code_contains": "print(result)",
             "variables": {"result": 6}},
        ],
    },
    {
        "id": "TR-03",
        "title": "Two-pointer swap",
        "code": (
            "arr = [3, 1, 2]\n"
            "i = 0\n"
            "j = 2\n"
            "if arr[i] > arr[j]:\n"
            "    arr[i], arr[j] = arr[j], arr[i]\n"
            "print(arr)\n"
        ),
        "milestones": [
            {"description": "before swap arr=[3,1,2], pointers i=0 j=2",
             "code_contains": "arr[i], arr[j] = arr[j], arr[i]",
             "variables": {"i": 0, "j": 2, "arr": [3, 1, 2]}},
            {"description": "after swap arr=[2,1,3]",
             "code_contains": "print(arr)",
             "variables": {"arr": [2, 1, 3]}},
        ],
    },
    {
        "id": "TR-04",
        "title": "While countdown",
        "code": (
            "n = 3\n"
            "while n > 0:\n"
            "    n = n - 1\n"
        ),
        "milestones": [
            {"description": "first decrement lands n=2",
             "code_contains": "n = n - 1",
             "variables": {"n": 2}},
            {"description": "loop exits with n=0 (condition line sees the final state)",
             "code_contains": "while n > 0",
             "variables": {"n": 0}},
        ],
    },
    {
        "id": "TR-05",
        "title": "String built in reverse",
        "code": (
            "out = \"\"\n"
            "for ch in \"abc\":\n"
            "    out = ch + out\n"
            "print(out)\n"
        ),
        "milestones": [
            {"description": "entering iteration 1 with out still empty",
             "code_contains": "out = ch + out",
             "variables": {"ch": "a", "out": ""}},
            {"description": "entering iteration 2 with out='a' (the post-iteration-1 state)",
             "code_contains": "out = ch + out",
             "variables": {"ch": "b", "out": "a"}},
            {"description": "final out='cba'",
             "code_contains": "print(out)",
             "variables": {"out": "cba"}},
        ],
    },
    {
        "id": "TR-06",
        "title": "Conditional collection build",
        "code": (
            "nums = [1, 2, 3, 4]\n"
            "evens = []\n"
            "for n in nums:\n"
            "    if n % 2 == 0:\n"
            "        evens.append(n)\n"
            "print(evens)\n"
        ),
        "milestones": [
            {"description": "empty before the loop",
             "code_contains": "for n in nums:",
             "variables": {"evens": []}},
            {"description": "about to append 2 (evens still empty at the append line)",
             "code_contains": "evens.append(n)",
             "variables": {"n": 2, "evens": []}},
            {"description": "checking 3 after 2 was appended (evens=[2])",
             "code_contains": "if n % 2 == 0:",
             "variables": {"n": 3, "evens": [2]}},
            {"description": "final evens=[2,4]",
             "code_contains": "print(evens)",
             "variables": {"evens": [2, 4]}},
        ],
    },
]
