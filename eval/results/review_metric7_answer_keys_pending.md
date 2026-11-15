# Metric 7 — Answer-Key Accuracy: independent answers (fill BEFORE seeing keys)

Answer each MCQ/MSQ below from your OWN knowledge. Do NOT look at the
answer keys — they stay sealed until your answers are frozen.
MCQ: write the ONE option number. MSQ: write ALL option numbers that
apply, comma separated (e.g. `1,3`). The interview question (Q3) is
judged separately by the LLM and does not need a written answer here.

When done, copy your answers into eval/results/metric7_user_answers.json
in this shape:
  {"QZ-01": {"q0": "1", "q1": "2,4"}, ...}

Then run: .venv\Scripts\python.exe eval\compare_answer_keys.py

## QZ-01 — recursion — quiz `quiz_f80b2e508f`
Problem: Write a recursive function factorial(n) that returns n! for n >= 0. Example: factorial(5) = 120.

### Q1 (mcq)
Which of the following best describes the role of the base case in a recursive factorial function?
   1. It provides the initial value that all recursive calls eventually multiply together.
   2. It ensures that the function will terminate by handling the smallest input value.
   3. It creates a new stack frame for each recursive call.
   4. It is used to optimize the recursion by caching results.
   YOUR ANSWER: ______

### Q2 (msq)
Select all statements that are true about the stack frames created during the execution of factorial(4). (Choose 2 correct statements)
   1. Each call to factorial creates a new stack frame that holds its own copy of the parameter n.
   2. The stack frames are reused across recursive calls, so only one frame exists at a time.
   3. When factorial(4) calls factorial(3), the value of n in the outer frame remains 4 until the inner call returns.
   4. The return value from factorial(3) is automatically multiplied by 4 in the outer frame.
   YOUR ANSWER: ______

## QZ-02 — recursion — quiz `quiz_96a73de8ac`
Problem: Write a recursive function fib(n) returning the nth Fibonacci number (fib(0)=0, fib(1)=1).

### Q1 (mcq)
Which statement best describes the role of a base case in a recursive function?
   1. It provides the initial value that all recursive calls eventually return.
   2. It prevents infinite recursion by terminating the call chain.
   3. It is only used when the function has no parameters.
   4. It ensures that the function uses a loop instead of recursion.
   YOUR ANSWER: ______

### Q2 (msq)
Select all statements that are true about the stack frames created during recursion (choose 2).
   1. Each recursive call creates a new stack frame with its own local variables.
   2. The stack frames are reused for subsequent calls after the previous one returns.
   3. The return value of a recursive call is automatically added to the caller's stack frame.
   4. The depth of recursion determines how many stack frames exist simultaneously.
   YOUR ANSWER: ______

## QZ-03 — recursion — quiz `quiz_571e63c7d4`
Problem: Write a recursive function sum_list(nums) that adds up all numbers in a list.

### Q1 (mcq)
Which of the following best describes the role of the base case in a recursive function?
   1. It provides the initial value that all recursive calls will add to.
   2. It stops the recursion when a simple condition is met, preventing infinite calls.
   3. It determines the order in which recursive calls are executed.
   4. It is only needed for tail-recursive functions.
   YOUR ANSWER: ______

### Q2 (msq)
Select all statements that correctly explain how values are propagated back through recursive calls in sum_list. (Choose all that apply)
   1. Each recursive call adds its first element to the result of the deeper call.
   2. The return value of the deepest call is multiplied by the number of calls.
   3. The stack frames are discarded after each call returns.
   4. The final result is computed only after all calls have returned.
   YOUR ANSWER: ______

## QZ-04 — recursion — quiz `quiz_77aab14d89`
Problem: Write a recursive function power(base, exp) that computes base raised to exp without using ** or pow().

### Q1 (mcq)
Which statement best describes why the base case is essential in a recursive function?
   1. It ensures the function eventually terminates by preventing infinite recursion.
   2. It allows the function to use a different algorithm for small inputs.
   3. It guarantees that the function will always return a numeric value.
   4. It optimizes the function by caching results for repeated calls.
   YOUR ANSWER: ______

### Q2 (msq)
Select all statements that correctly describe the role of the stack in recursion (choose 2).
   1. Each recursive call creates a new stack frame that stores its local variables.
   2. The stack frame of a recursive call is reused by all subsequent calls.
   3. The return value of a recursive call is stored in the caller’s stack frame.
   4. The stack automatically frees memory for a frame after the function returns.
   YOUR ANSWER: ______

## QZ-05 — sorting — quiz `quiz_d976aced6f`
Problem: Implement bubble_sort(nums) that sorts a list of integers in ascending order and returns it.

### Q1 (mcq)
Which of the following statements best describes the role of the outer loop in a standard bubble sort algorithm?
   1. It ensures that each element is compared with every other element exactly once
   2. It guarantees that the largest unsorted element moves to its final position in each pass
   3. It performs a single pass over the array to sort it completely
   4. It swaps elements only when the first element is larger than the second
   YOUR ANSWER: ______

### Q2 (msq)
Select all statements that are true about bubble sort's stability and time complexity.
   1. Bubble sort is stable because it only swaps adjacent elements
   2. Its worst-case time complexity is O(n^2)
   3. It can be made stable by using a temporary variable during swaps
   4. Its best-case time complexity is O(n) when the input is already sorted
   YOUR ANSWER: ______

## QZ-06 — sorting — quiz `quiz_51cba8bda8`
Problem: Implement selection_sort(nums) that sorts a list of integers in ascending order and returns it.

### Q1 (mcq)
Which of the following statements best describes the role of the outer loop in selection sort?
   1. It repeatedly selects the smallest unsorted element and places it at the end of the sorted portion.
   2. It repeatedly selects the smallest unsorted element and places it at the beginning of the sorted portion.
   3. It repeatedly selects the largest unsorted element and places it at the beginning of the sorted portion.
   4. It repeatedly selects the largest unsorted element and places it at the end of the sorted portion.
   YOUR ANSWER: ______

### Q2 (msq)
Select all statements that are true about selection sort's stability and time complexity.
   1. Selection sort is stable if implemented with a temporary variable for swapping.
   2. Selection sort has a best-case time complexity of O(n).
   3. Selection sort always performs O(n^2) comparisons regardless of input order.
   4. Selection sort can be made stable by using a sentinel value.
   YOUR ANSWER: ______

## QZ-07 — sorting — quiz `quiz_f8ae04bd16`
Problem: Implement insertion_sort(nums) that sorts a list of integers in ascending order and returns it.

### Q1 (mcq)
In the provided insertion sort implementation, what is the primary role of the variable `key`?
   1. To store the index of the last element in the sorted portion of the array
   2. To hold the current element being inserted so it can be placed in its correct position after shifting
   3. To count the number of swaps performed during the current iteration
   4. To mark the boundary between the sorted and unsorted parts of the array
   YOUR ANSWER: ______

### Q2 (msq)
Which of the following statements are true regarding the behavior and properties of the provided insertion sort algorithm? (Select all that apply)
   1. The algorithm is stable, meaning equal elements retain their relative order from the input
   2. The worst-case time complexity is O(n log n) when the input is reverse sorted
   3. The algorithm performs in-place sorting with O(1) auxiliary space
   4. The while loop condition `arr[j] > key` ensures that elements equal to `key` are not shifted, preserving stability
   YOUR ANSWER: ______

## QZ-08 — sorting — quiz `quiz_bc7fcf4aa2`
Problem: Implement merge_sort(nums) that sorts a list of integers in ascending order and returns it.

### Q1 (mcq)
In the provided merge_sort implementation, why is the condition `left[i] <= right[j]` used instead of `left[i] < right[j]` during the merge phase?
   1. To ensure that the algorithm runs in O(n log n) time complexity
   2. To guarantee that the sort is stable, preserving the relative order of equal elements
   3. To prevent index out-of-bounds errors when accessing the left and right subarrays
   4. To minimize the number of comparisons required to merge the two halves
   YOUR ANSWER: ______

### Q2 (msq)
Which of the following statements correctly describe the theoretical properties or mechanics of the merge sort algorithm as implemented in the code? Select all that apply.
   1. The algorithm is a comparison-based sort that relies on dividing the input into smaller subproblems.
   2. The space complexity is O(n) because new lists are created for the left and right halves and the final merged output.
   3. The algorithm is unstable because it swaps elements in place during the merge process.
   4. The time complexity is O(n log n) in the worst case because the list is halved log n times and merged in linear time.
   5. The base case `len(nums) <= 1` is necessary to prevent infinite recursion in the divide step.
   YOUR ANSWER: ______

## QZ-09 — arrays_two_pointer — quiz `quiz_6ad332afb4`
Problem: Implement is_palindrome(s) that checks whether a string reads the same forwards and backwards.

### Q1 (mcq)
In the two-pointer palindrome check shown in your code, what do the variables i and j primarily represent?
   1. The characters currently being compared from the left and right ends
   2. The index positions of the characters being compared from the left and right ends
   3. The number of character pairs that have matched so far
   4. The length of the substring still needing verification
   YOUR ANSWER: ______

### Q2 (msq)
Exactly four of the following statements about the two-pointer technique are correct. Select all correct statements.
   1. The two pointers must always begin at index 0 and index len(s) - 1.
   2. Advancing both pointers toward each other shrinks the unchecked portion by two positions per loop iteration.
   3. The loop condition must be i <= j so that the middle character of an odd-length string is explicitly checked.
   4. Pointer updates must always keep indices within valid array bounds to avoid runtime errors.
   5. The expression s[i] != s[j] compares the values stored at indices i and j, not the indices themselves.
   6. If s[i] != s[j] at any point, the string cannot be a palindrome and the search can stop immediately.
   YOUR ANSWER: ______

## QZ-10 — arrays_two_pointer — quiz `quiz_152bd5b9df`
Problem: Implement pair_sum(nums, target) that on a sorted list returns the indices of two numbers adding up to target, or None.

### Q1 (mcq)
Which of the following best describes the invariant maintained by the two-pointer algorithm in pair_sum?
   1. The sum of nums[left] and nums[right] is always equal to target
   2. The left pointer never exceeds the right pointer
   3. The left pointer always points to the smallest element not yet considered
   4. The right pointer always points to the largest element not yet considered
   YOUR ANSWER: ______

### Q2 (msq)
Select all statements that are true about the pair_sum implementation: (choose all that apply)
   1. It returns the indices of the first pair that sums to target
   2. It may return indices in any order
   3. It guarantees O(n) time complexity
   4. It requires the input array to be sorted
   YOUR ANSWER: ______

## QZ-11 — arrays_two_pointer — quiz `quiz_034e9e1bfb`
Problem: Implement reverse_list(nums) that reverses a list in place and returns it.

### Q1 (mcq)
Which of the following best describes the loop invariant maintained during the two-pointer reversal of a list?
   1. Elements between indices i and j are already reversed
   2. Elements outside the range [i, j] are unchanged and will remain unchanged
   3. The sum of elements at positions i and j stays constant
   4. The list is sorted in ascending order during the loop
   YOUR ANSWER: ______

### Q2 (msq)
Select all statements that are true about the two-pointer reversal algorithm: (choose all that apply)
   1. The algorithm runs in O(n) time
   2. It requires O(n) additional space
   3. It can be implemented recursively
   4. The loop terminates when i equals j
   YOUR ANSWER: ______

## QZ-12 — arrays_two_pointer — quiz `quiz_917c1fd965`
Problem: Implement move_zeroes(nums) that moves all zeroes in a list to the end while keeping the order of the rest.

### Q1 (mcq)
Which of the following best describes the role of the 'insert' pointer in the move_zeroes algorithm?
   1. It tracks the position where the next non-zero element should be placed.
   2. It counts the total number of zeros encountered so far.
   3. It marks the end of the array after all zeros have been moved.
   4. It indicates the current index being examined during iteration.
   YOUR ANSWER: ______

### Q2 (msq)
Select all statements that are true about the loop invariant maintained by the algorithm: "All elements before index 'insert' are non‑zero and in original order."
   1. The invariant holds after each iteration of the for‑loop.
   2. The invariant is violated when a zero is encountered in the input.
   3. The invariant remains true until the while‑loop starts.
   4. The invariant guarantees that the relative order of non‑zeros is preserved.
   YOUR ANSWER: ______
