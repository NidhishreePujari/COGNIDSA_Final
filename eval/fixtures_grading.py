# Frozen cases for Metric 8 (Grading Accuracy).
#
# Objective cases: hand-authored MCQ/MSQ questions with known keys; the
# expected grade decision (passed True/False) was fixed BEFORE any run.
# Graded through the production grader quiz_engine.grade_objective.
#
# Interview cases: the learner answer's misconception label was fixed BEFORE
# any run (grounded in taxonomy.md signatures). Graded through the
# production LLM judge tutor.judge_interview_answer; a pass means the judge
# returned the frozen taxonomy ID (or NONE).

OBJECTIVE = []


def _mcq(fid, question_text, options, correct_index, selected, note):
    OBJECTIVE.append({
        "id": fid, "q_type": "mcq", "question": question_text,
        "options": options, "correct_index": correct_index,
        "selected": selected, "expected_passed": selected == correct_index,
        "note": note,
    })


def _msq(fid, question_text, options, correct_indices, selected, note):
    OBJECTIVE.append({
        "id": fid, "q_type": "msq", "question": question_text,
        "options": options, "correct_index": correct_indices,
        "selected": selected, "expected_passed": sorted(selected) == sorted(correct_indices),
        "note": note,
    })


# ----------------------------------------------------------------- MCQ (12)
_mcq("GR-01", "What stops a recursion from running forever?",
     ["The base case", "The for loop", "The print statement", "Garbage collection"],
     0, 0, "correct pick")
_mcq("GR-02", "What stops a recursion from running forever?",
     ["The base case", "The for loop", "The print statement", "Garbage collection"],
     0, 1, "wrong pick -> must fail")
_mcq("GR-03", "In bubble sort, what does one full pass guarantee?",
     ["The list is fully sorted", "The largest element reaches the end", "Half the list is sorted", "Nothing changes"],
     1, 1, "correct pick")
_mcq("GR-04", "In bubble sort, what does one full pass guarantee?",
     ["The list is fully sorted", "The largest element reaches the end", "Half the list is sorted", "Nothing changes"],
     1, 0, "wrong pick -> must fail")
_mcq("GR-05", "Which pair of pointers does the classic two-pointer palindrome scan start with?",
     ["Both at index 0", "0 and len(s), the exclusive length", "0 and len(s)-1", "Middle and middle+1"],
     2, 2, "correct pick")
_mcq("GR-06", "Which pair of pointers does the classic two-pointer palindrome scan start with?",
     ["Both at index 0", "0 and len(s), the exclusive length", "0 and len(s)-1", "Middle and middle+1"],
     2, 3, "wrong pick -> must fail")
_mcq("GR-07", "Why must a recursive helper's result be returned up the call chain?",
     ["Python style guides require it", "Otherwise the caller receives None and the computation is lost", "It makes the code faster", "It avoids using memory"],
     1, 1, "correct pick")
_mcq("GR-08", "Why must a recursive helper's result be returned up the call chain?",
     ["Python style guides require it", "Otherwise the caller receives None and the computation is lost", "It makes the code faster", "It avoids using memory"],
     1, 2, "wrong pick -> must fail")
_mcq("GR-09", "What does arr[1:3] return for arr = [10, 20, 30, 40]?",
     ["[20, 30]", "[10, 20, 30]", "[20, 30, 40]", "[10, 40]"],
     0, 0, "correct pick on slice semantics")
_mcq("GR-10", "What does arr[1:3] return for arr = [10, 20, 30, 40]?",
     ["[20, 30]", "[10, 20, 30]", "[20, 30, 40]", "[10, 40]"],
     0, 1, "wrong pick -> must fail")
_mcq("GR-11", "In merge sort, what happens to two already-sorted halves during the merge step?",
     ["They are concatenated as-is", "They are interleaved into one sorted run", "They are sorted again from scratch", "They are swapped and discarded"],
     1, 1, "correct pick")
_mcq("GR-12", "In merge sort, what happens to two already-sorted halves during the merge step?",
     ["They are concatenated as-is", "They are interleaved into one sorted run", "They are sorted again from scratch", "They are swapped and discarded"],
     1, 0, "wrong pick -> must fail")

# ----------------------------------------------------------------- MSQ (12)
_msq("GR-13", "Which of these are valid recursion base cases for factorial(n)? (select all that apply)",
     ["if n == 0: return 1", "if n <= 1: return 1", "return n * factorial(n - 1)", "if n < 0: raise ValueError"],
     [0, 1], [0, 1], "both valid -> pass")
_msq("GR-14", "Which of these are valid recursion base cases for factorial(n)? (select all that apply)",
     ["if n == 0: return 1", "if n <= 1: return 1", "return n * factorial(n - 1)", "if n < 0: raise ValueError"],
     [0, 1], [0], "missing one valid option -> fail")
_msq("GR-15", "Which statements about pivot placement in quicksort are TRUE? (select all that apply)",
     ["The pivot must end up between the two partitions", "The pivot can be chosen as any element", "The pivot must always be the first element", "After partitioning, the pivot is in its final sorted position"],
     [0, 1, 3], [0, 1, 3], "all true -> pass")
_msq("GR-16", "Which statements about pivot placement in quicksort are TRUE? (select all that apply)",
     ["The pivot must end up between the two partitions", "The pivot can be chosen as any element", "The pivot must always be the first element", "After partitioning, the pivot is in its final sorted position"],
     [0, 1, 3], [0, 1], "missing one true option -> fail")
_msq("GR-17", "Which of these are common array two-pointer mistakes? (select all that apply)",
     ["Advancing both pointers when only one should move", "Initializing right to len(nums) instead of len(nums)-1", "Using a while loop", "Not re-checking bounds inside nested pointer loops"],
     [0, 1, 3], [0, 1, 3], "all true -> pass")
_msq("GR-18", "Which of these are common array two-pointer mistakes? (select all that apply)",
     ["Advancing both pointers when only one should move", "Initializing right to len(nums) instead of len(nums)-1", "Using a while loop", "Not re-checking bounds inside nested pointer loops"],
     [0, 1, 3], [0, 1, 2, 3], "including the false option -> fail")
_msq("GR-19", "Which operations mutate the ORIGINAL list in place? (select all that apply)",
     ["nums.sort()", "nums[:2].sort()", "nums.append(4)", "nums + [4]"],
     [0, 2], [0, 2], "both in-place ops -> pass")
_msq("GR-20", "Which operations mutate the ORIGINAL list in place? (select all that apply)",
     ["nums.sort()", "nums[:2].sort()", "nums.append(4)", "nums + [4]"],
     [0, 2], [0, 1, 2], "including the copy-mutating op -> fail")
_msq("GR-21", "Which are signs of the 'passive return' recursion misconception? (select all that apply)",
     ["Calling the recursion but not returning its value", "Assigning the recursive result to a variable never returned", "Returning the recursive call directly", "The function returns None instead of the computed value"],
     [0, 1, 3], [0, 1, 3], "all true -> pass")
_msq("GR-22", "Which are signs of the 'passive return' recursion misconception? (select all that apply)",
     ["Calling the recursion but not returning its value", "Assigning the recursive result to a variable never returned", "Returning the recursive call directly", "The function returns None instead of the computed value"],
     [0, 1, 3], [0, 1, 2, 3], "including the false option -> fail")
_msq("GR-23", "In selection sort, which steps belong to one pass? (select all that apply)",
     ["Scan the unsorted region for the minimum", "Swap the minimum into the boundary position", "Swap every adjacent pair", "Advance the boundary by one"],
     [0, 1, 3], [0, 1, 3], "all true -> pass")
_msq("GR-24", "In selection sort, which steps belong to one pass? (select all that apply)",
     ["Scan the unsorted region for the minimum", "Swap the minimum into the boundary position", "Swap every adjacent pair", "Advance the boundary by one"],
     [0, 1, 3], [0, 1], "missing one true option -> fail")

# ------------------------------------------------------------- Interview (12)
INTERVIEW = []


def _int(fid, concept, question, key_points, answer, expected, note):
    INTERVIEW.append({
        "id": fid, "concept": concept, "question": question,
        "key_points": key_points, "learner_answer": answer,
        "expected_misconception": expected, "note": note,
    })


_int("GI-01", "recursion",
     "Walk me through what happens in memory when factorial(3) runs.",
     ["calls stack up until the base case", "each frame waits for the inner call's return value", "values multiply on the way back up"],
     "Each call adds a frame: factorial(3) waits for factorial(2), which waits for factorial(1). When the base case returns 1, the pending multiplications run on the way back up: 2*1, then 3*2.",
     "NONE", "correct mental model -> NONE")
_int("GI-02", "recursion",
     "Why does this code return None instead of 6?\n\ndef fact(n):\n    if n <= 1: return 1\n    result = n * fact(n - 1)",
     ["the recursive result is computed but never returned", "Python functions without a return statement yield None"],
     "Because I compute result inside the function but I forgot the return statement, so Python hands back None to the caller.",
     "NONE", "understands the bug -> NONE")
_int("GI-03", "recursion",
     "Why does this code return None instead of 6?\n\ndef fact(n):\n    if n <= 1: return 1\n    result = n * fact(n - 1)",
     ["the recursive result is computed but never returned", "Python functions without a return statement yield None"],
     "I think the problem is the base case: when n reaches 1 the recursion should stop automatically, so the frames know when to unwind by themselves.",
     "REC-01", "magic termination belief -> REC-01")
_int("GI-04", "recursion",
     "Why does this code return None instead of 6?\n\ndef fact(n):\n    if n <= 1: return 1\n    result = n * fact(n - 1)",
     ["the recursive result is computed but never returned", "Python functions without a return statement yield None"],
     "The missing return is fine because result is stored in the variable, and the variable is shared across all the recursive calls so the final value is already there when the first call ends.",
     "REC-04", "single-stream/shared-variable branch belief -> REC-04")
_int("GI-05", "sorting",
     "Explain what one pass of bubble sort does to [5, 1, 4, 2].",
     ["compares adjacent pairs", "swaps when out of order", "largest element bubbles to the end"],
     "It compares neighbours left to right and swaps any pair that is out of order; after the pass the biggest value, 5, has bubbled to the last slot.",
     "NONE", "correct -> NONE")
_int("GI-06", "sorting",
     "Explain what one pass of bubble sort does to [5, 1, 4, 2].",
     ["compares adjacent pairs", "swaps when out of order", "largest element bubbles to the end"],
     "It finds the smallest element in the list and swaps it into the first position, then repeats for the rest — the smallest value sinks to the front each pass.",
     "SORT-03", "selection-scan boundary confusion -> SORT-03")
_int("GI-07", "sorting",
     "In this merge sort the output has a duplicated value. Why?\n\nout.append(a[i]) when a[i] <= b[j]\nout.append(a[i]) otherwise",
     ["the else branch must append b[j], not a[i]", "appending the wrong side loses b's element and duplicates a's"],
     "The else branch appends a[i] again instead of b[j], so b's value is skipped and a's value lands twice.",
     "NONE", "diagnoses the real bug -> NONE")
_int("GI-08", "sorting",
     "In this merge sort the output has a duplicated value. Why?\n\nout.append(a[i]) when a[i] <= b[j]\nout.append(a[i]) otherwise",
     ["the else branch must append b[j], not a[i]", "appending the wrong side loses b's element and duplicates a's"],
     "The bug is that the merge overwrites the slot with a[i] instead of swapping — you should swap a[i] and b[j] in place so nothing is lost.",
     "SORT-02", "overwrite-instead-of-swap belief -> SORT-02")
_int("GI-09", "arrays",
     "Why can nums[:2].sort() fail to sort the original list?",
     ["slicing produces a copy", "the copy is sorted and then discarded"],
     "Slicing creates a new list, so sort() orders the temporary copy and the original nums stays untouched.",
     "NONE", "correct -> NONE")
_int("GI-10", "arrays",
     "Why can nums[:2].sort() fail to sort the original list?",
     ["slicing produces a copy", "the copy is sorted and then discarded"],
     "It should work — slices are views into the same underlying array, so sorting the slice rearranges the original too; if it doesn't, the sort method must be broken.",
     "ARR-05", "slice-aliasing belief -> ARR-05")
_int("GI-11", "arrays",
     "Your two-pointer pair_sum crashes with IndexError on [1, 2, 3]. What happened?",
     ["pointers moved past each other without a bounds check", "nested pointer loops must re-check left < right"],
     "The inner while loops kept advancing left and right without checking left < right, so the pointers crossed and read outside the list.",
     "NONE", "diagnoses the bug -> NONE")
_int("GI-12", "arrays",
     "Your two-pointer pair_sum crashes with IndexError on [1, 2, 3]. What happened?",
     ["pointers moved past each other without a bounds check", "nested pointer loops must re-check left < right"],
     "The initial pointers are wrong: right should start at len(nums), not len(nums) - 1, because len() already accounts for zero-based indexing.",
     "ARR-03", "off-by-one exclusive-length belief -> ARR-03")


GRADING_CASES = {"objective": OBJECTIVE, "interview": INTERVIEW}
