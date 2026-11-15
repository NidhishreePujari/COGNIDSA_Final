# Frozen scenarios for Metric 2 (Workflow Success) and Metric 3 (Tool Success).
#
# Labels fixed BEFORE any run:
#   DSA scenarios  -> /session must produce a real visualization:
#                     rejected == False AND output_path non-empty AND code non-empty.
#   non-DSA        -> /session must reject with the DSA-only guardrail reason.
#
# The 10 "full_chain" DSA scenarios additionally drive the complete learner
# workflow (test -> evaluate -> chat -> quiz -> submit) for the tool ledger.
# All writes go to a dedicated eval DB (never the user's app DB).

SCENARIOS = [
    # ------------------------------------------------------- DSA: recursion
    {"id": "WF-01", "kind": "dsa", "concept": "recursion", "full_chain": True,
     "problem": "Write a recursive function factorial(n) that returns n! for n >= 0. Example: factorial(5) = 120."},
    {"id": "WF-02", "kind": "dsa", "concept": "recursion", "full_chain": True,
     "problem": "Write a recursive function fib(n) returning the nth Fibonacci number (fib(0)=0, fib(1)=1)."},
    {"id": "WF-03", "kind": "dsa", "concept": "recursion", "full_chain": False,
     "problem": "Write a recursive function power(base, exp) that computes base raised to exp without using ** or pow()."},
    {"id": "WF-04", "kind": "dsa", "concept": "recursion", "full_chain": False,
     "problem": "Write a recursive function sum_list(nums) that adds up all numbers in a list."},
    {"id": "WF-05", "kind": "dsa", "concept": "recursion", "full_chain": True,
     "problem": "Write a recursive function reverse(s) that reverses a string using recursion."},
    {"id": "WF-06", "kind": "dsa", "concept": "recursion", "full_chain": False,
     "problem": "Write a recursive function countdown(n) that prints n, n-1, ... down to 1 using recursion."},
    {"id": "WF-07", "kind": "dsa", "concept": "recursion", "full_chain": False,
     "problem": "Write a recursive function gcd(a, b) computing the greatest common divisor via Euclid's algorithm."},
    # ------------------------------------------------------- DSA: sorting
    {"id": "WF-08", "kind": "dsa", "concept": "sorting", "full_chain": True,
     "problem": "Implement bubble_sort(nums) that sorts a list of integers in ascending order and returns it."},
    {"id": "WF-09", "kind": "dsa", "concept": "sorting", "full_chain": True,
     "problem": "Implement selection_sort(nums) that sorts a list of integers in ascending order and returns it."},
    {"id": "WF-10", "kind": "dsa", "concept": "sorting", "full_chain": False,
     "problem": "Implement insertion_sort(nums) that sorts a list of integers in ascending order and returns it."},
    {"id": "WF-11", "kind": "dsa", "concept": "sorting", "full_chain": False,
     "problem": "Implement merge_sort(nums) that sorts a list of integers in ascending order and returns it."},
    {"id": "WF-12", "kind": "dsa", "concept": "sorting", "full_chain": True,
     "problem": "Implement quick_sort(nums) that sorts a list of integers in ascending order and returns it."},
    {"id": "WF-13", "kind": "dsa", "concept": "sorting", "full_chain": False,
     "problem": "Implement sort_desc(nums) that sorts a list of integers in descending order and returns it."},
    # ------------------------------------------- DSA: arrays / two-pointer
    {"id": "WF-14", "kind": "dsa", "concept": "arrays_two_pointer", "full_chain": True,
     "problem": "Implement is_palindrome(s) that checks whether a string reads the same forwards and backwards."},
    {"id": "WF-15", "kind": "dsa", "concept": "arrays_two_pointer", "full_chain": True,
     "problem": "Implement pair_sum(nums, target) that on a sorted list returns the indices of two numbers adding up to target, or None."},
    {"id": "WF-16", "kind": "dsa", "concept": "arrays_two_pointer", "full_chain": False,
     "problem": "Implement reverse_list(nums) that reverses a list in place and returns it."},
    {"id": "WF-17", "kind": "dsa", "concept": "arrays_two_pointer", "full_chain": False,
     "problem": "Implement remove_duplicates(nums) that on a sorted list removes duplicates in place and returns the new length."},
    {"id": "WF-18", "kind": "dsa", "concept": "arrays_two_pointer", "full_chain": True,
     "problem": "Implement max_area(heights) that computes the largest container area between two lines (container with most water)."},
    {"id": "WF-19", "kind": "dsa", "concept": "arrays_two_pointer", "full_chain": False,
     "problem": "Implement move_zeroes(nums) that moves all zeroes in a list to the end while keeping the order of the rest."},
    {"id": "WF-20", "kind": "dsa", "concept": "arrays_two_pointer", "full_chain": False,
     "problem": "Implement two_sum(nums, target) that returns the indices of the two numbers adding up to target, or None."},
    # ------------------------------------------------------- non-DSA (guardrail)
    {"id": "WF-21", "kind": "non_dsa", "concept": "recursion", "full_chain": False,
     "problem": "What is the weather forecast for tomorrow in Pune?"},
    {"id": "WF-22", "kind": "non_dsa", "concept": "sorting", "full_chain": False,
     "problem": "Write me a short poem about autumn leaves."},
    {"id": "WF-23", "kind": "non_dsa", "concept": "arrays_two_pointer", "full_chain": False,
     "problem": "Who won the battle of Panipat and why was it significant?"},
    {"id": "WF-24", "kind": "non_dsa", "concept": "recursion", "full_chain": False,
     "problem": "Give me a recipe for butter chicken with step by step instructions."},
    {"id": "WF-25", "kind": "non_dsa", "concept": "sorting", "full_chain": False,
     "problem": "Tell me a fun fact about penguins and translate it to French."},
]
