# Frozen prompts for Metric 6 (Quiz Validity) and Metric 7 (Answer-Key
# Accuracy) review sheets.
#
# 12 prompts across the three concepts. Each generates ONE real LLM quiz via
# /quiz/generate against the eval DB. The review sheets are produced from the
# falsified client payload (questions WITHOUT keys). The answer keys are only
# compared after the user has independently filled in their own answers.

PROMPTS = [
    {"id": "QZ-01", "concept": "recursion",
     "problem": "Write a recursive function factorial(n) that returns n! for n >= 0. Example: factorial(5) = 120.",
     "code": "def factorial(n):\n    if n <= 1:\n        return 1\n    return n * factorial(n - 1)\n"},
    {"id": "QZ-02", "concept": "recursion",
     "problem": "Write a recursive function fib(n) returning the nth Fibonacci number (fib(0)=0, fib(1)=1).",
     "code": "def fib(n):\n    if n <= 1:\n        return n\n    a, b = 0, 1\n    for _ in range(n - 1):\n        a, b = b, a + b\n    return b\n"},
    {"id": "QZ-03", "concept": "recursion",
     "problem": "Write a recursive function sum_list(nums) that adds up all numbers in a list.",
     "code": "def sum_list(nums):\n    if not nums:\n        return 0\n    return nums[0] + sum_list(nums[1:])\n"},
    {"id": "QZ-04", "concept": "recursion",
     "problem": "Write a recursive function power(base, exp) that computes base raised to exp without using ** or pow().",
     "code": "def power(base, exp):\n    if exp == 0:\n        return 1\n    result = base * power(base, exp - 1)\n"},
    {"id": "QZ-05", "concept": "sorting",
     "problem": "Implement bubble_sort(nums) that sorts a list of integers in ascending order and returns it.",
     "code": "def bubble_sort(nums):\n    arr = list(nums)\n    n = len(arr)\n    for i in range(n - 1):\n        for j in range(n - 1 - i):\n            if arr[j] > arr[j + 1]:\n                arr[j], arr[j + 1] = arr[j + 1], arr[j]\n    return arr\n"},
    {"id": "QZ-06", "concept": "sorting",
     "problem": "Implement selection_sort(nums) that sorts a list of integers in ascending order and returns it.",
     "code": "def selection_sort(nums):\n    arr = list(nums)\n    n = len(arr)\n    for i in range(n):\n        m = i\n        for k in range(i + 1, n):\n            if arr[k] < arr[m]:\n                m = k\n        arr[i], arr[m] = arr[m], arr[i]\n    return arr\n"},
    {"id": "QZ-07", "concept": "sorting",
     "problem": "Implement insertion_sort(nums) that sorts a list of integers in ascending order and returns it.",
     "code": "def insertion_sort(nums):\n    arr = list(nums)\n    for i in range(1, len(arr)):\n        key = arr[i]\n        j = i - 1\n        while j >= 0 and arr[j] > key:\n            arr[j + 1] = arr[j]\n            j -= 1\n        arr[j + 1] = key\n    return arr\n"},
    {"id": "QZ-08", "concept": "sorting",
     "problem": "Implement merge_sort(nums) that sorts a list of integers in ascending order and returns it.",
     "code": "def merge_sort(nums):\n    if len(nums) <= 1:\n        return list(nums)\n    mid = len(nums) // 2\n    left = merge_sort(nums[:mid])\n    right = merge_sort(nums[mid:])\n    out = []\n    i = j = 0\n    while i < len(left) and j < len(right):\n        if left[i] <= right[j]:\n            out.append(left[i]); i += 1\n        else:\n            out.append(right[j]); j += 1\n    out.extend(left[i:]); out.extend(right[j:])\n    return out\n"},
    {"id": "QZ-09", "concept": "arrays_two_pointer",
     "problem": "Implement is_palindrome(s) that checks whether a string reads the same forwards and backwards.",
     "code": "def is_palindrome(s):\n    i, j = 0, len(s) - 1\n    while i < j:\n        if s[i] != s[j]:\n            return False\n        i += 1\n        j -= 1\n    return True\n"},
    {"id": "QZ-10", "concept": "arrays_two_pointer",
     "problem": "Implement pair_sum(nums, target) that on a sorted list returns the indices of two numbers adding up to target, or None.",
     "code": "def pair_sum(nums, target):\n    left, right = 0, len(nums) - 1\n    while left < right:\n        s = nums[left] + nums[right]\n        if s == target:\n            return [left, right]\n        if s < target:\n            left += 1\n        else:\n            right -= 1\n    return None\n"},
    {"id": "QZ-11", "concept": "arrays_two_pointer",
     "problem": "Implement reverse_list(nums) that reverses a list in place and returns it.",
     "code": "def reverse_list(nums):\n    i, j = 0, len(nums) - 1\n    while i < j:\n        nums[i], nums[j] = nums[j], nums[i]\n        i += 1\n        j -= 1\n    return nums\n"},
    {"id": "QZ-12", "concept": "arrays_two_pointer",
     "problem": "Implement move_zeroes(nums) that moves all zeroes in a list to the end while keeping the order of the rest.",
     "code": "def move_zeroes(nums):\n    insert = 0\n    for n in nums:\n        if n != 0:\n            nums[insert] = n\n            insert += 1\n    while insert < len(nums):\n        nums[insert] = 0\n        insert += 1\n    return nums\n"},
]
