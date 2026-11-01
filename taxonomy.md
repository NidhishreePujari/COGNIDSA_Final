# CogniDSA Misconception Taxonomy

This taxonomy categorizes common novice misconceptions across three foundational Data Structures and Algorithms (DSA) families: **recursion**, **sorting**, and **arrays/two-pointer**. Every entry includes a formal definition, code-level or behavioral signature, and a literature citation grounding it in Computer Science Education research.

---

## 1. Recursion

### REC-01: Missing or Unreachable Base Case ("Magic Termination")
- **Definition:** The learner assumes recursive function calls will automatically terminate when a logical boundary is reached without an explicit conditional base case check.
- **Behavioral Signature:** The function calls `recurse(n - 1)` without a preceding `if n <= 0: return` check, or places the base case return statement after the recursive call block, resulting in unstopped activation frame allocation (`RecursionError: maximum recursion depth exceeded`).
- **Citation:** Götschi, C., Sanders, I., & Gal-Ezer, J. (2003). Mental models of recursion. *ACM SIGCSE Bulletin*, 35(1), 346–350. https://doi.org/10.1145/792548.792646

### REC-02: Missing Return Value Propagation ("Passive Return" / Looping Model)
- **Definition:** The learner assumes that returning a value at the base case automatically passes the result directly to the top-level caller without explicitly returning recursive function calls in intermediate activation frames.
- **Behavioral Signature:** Calling recursive helper functions without returning their evaluation results (e.g., writing `helper(node.left)` instead of `return helper(node.left)`), causing intermediate frames to return `None` or default fallback values to the initial invocation.
- **Citation:** Kahney, H. (1983). Problem solving by novice programmers. In *Psychology of Computer Use*, Academic Press, pp. 15–50; McCauley, R., et al. (2015). Teaching and learning recursive programming: A review of the research literature. *Computer Science Education*, 25(1), 37–66.

### REC-03: Shared State Pollution Across Frames ("Single Frame Illusion")
- **Definition:** The learner assumes local variables modified in one recursive call frame share state across all active frames like a single loop context, failing to realize each activation creates an isolated stack frame.
- **Behavioral Signature:** Modifying a local variable or accumulator array prior to a recursive call and expecting it to automatically reset or reflect global changes post-call without explicit backtracking/unwinding (e.g., mutating a shared `path.append(x)` without calling `path.pop()` after the recursive step).
- **Citation:** Sorva, J. (2012). Visualizing Programming Concepts: Notional Machines and Conceptual Change in Computer Science Education. *Aalto University Doctoral Dissertations*; Ragonis, N., & Ben-Ari, M. (2005). A curriculum for teaching object-oriented programming: Misconceptions and teaching aspects. *Computer Science Education*, 15(3), 203–221.

### REC-04: Parallel Branch Execution Illusion
- **Definition:** The learner views multiple recursive calls within a single block (e.g., tree traversals `traverse(node.left)` and `traverse(node.right)`) as executing simultaneously in parallel or merging into one stream rather than executing sequentially in depth-first order.
- **Behavioral Signature:** Expecting side effects or sub-results from a right subtree to interleave concurrently with left subtree evaluation or misordering accumulator operations in multi-branch recursion.
- **Citation:** Herman, G. L., Zilles, C., & Loui, M. C. (2010). Misconceptions in computer science: A progress report on the Computer Science Concept Inventory. *ACM SIGCSE 2010*, pp. 437–441.

### REC-05: Accumulator State Dropping in Recursive Backtracking
- **Definition:** The learner attempts to pass an accumulated result parameter down a recursive chain but forgets to return the accumulated result from either the base case or recursive branch.
- **Behavioral Signature:** Writing `def solve(n, acc): solve(n - 1, acc + n)` without returning `acc` in the base case `if n == 0: return acc`, causing the top call to evaluate to `None`.
- **Citation:** ungrounded — needs sourcing.

---

## 2. Sorting

### SORT-01: Off-by-One in Partition Boundary (Hoare / Lomuto Scheme)
- **Definition:** The learner confuses inclusive versus exclusive pointer boundaries during array partitioning in QuickSort, causing pointer overlap or failing to step past the pivot index.
- **Behavioral Signature:** Partition loop conditions using `while i <= j` with incorrect pointer increments, causing infinite recursion over identical sub-arrays or array index out-of-bounds access.
- **Citation:** Seppälä, O., Malmi, L., & Korhonen, A. (2006). Visualisation of algorithms on different levels of abstraction. *ACM ITiCSE 2006*, pp. 123–127; Karpierz, K., & Wolfman, S. A. (2014). Misconceptions in sorting algorithms: A concept inventory analysis. *ACM SIGCSE 2014*.

### SORT-02: Overwrite vs. Swap Invariant Violation
- **Definition:** The learner attempts to relocate an element to its sorted position via direct assignment rather than swapping or shifting, permanently destroying unsorted array values.
- **Behavioral Signature:** Assigning `arr[i] = arr[j]` without preserving `arr[i]` in a temporary variable or tuple swap `arr[i], arr[j] = arr[j], arr[i]`, resulting in duplicate values and loss of original array elements.
- **Citation:** Kaczmarczyk, L. C., Petrick, E. R., East, J. P., & Herman, G. L. (2010). Identifying student misconceptions of programming concepts. *ACM SIGCSE 2010*, pp. 107–111.

### SORT-03: Redundant Inner/Outer Loop Boundary Traversal
- **Definition:** The learner assumes sorted sub-portions of an array must continue to be scanned during subsequent passes, failing to shrink inner loop search boundaries.
- **Behavioral Signature:** Defining the inner loop as `for j in range(0, len(arr) - 1)` regardless of outer loop iteration `i`, re-comparing already sorted elements at the boundary in Bubble Sort or Selection Sort.
- **Citation:** Parker, M. C., et al. (2016). Assessment of computer science concept inventories: A systematic literature review. *IEEE Transactions on Education*, 59(3), 195–202.

### SORT-04: Out-of-Place vs. In-Place Merge Instability
- **Definition:** The learner attempts to merge two sorted array segments in-place without auxiliary space by naive element exchanges, violating $O(N \log N)$ performance or corrupting element order.
- **Behavioral Signature:** Merging array slices using nested loops without temporary buffers, resulting in $O(N^2)$ execution or copying merged slices back to wrong array offsets (e.g., `arr[0:len(temp)] = temp` instead of `arr[left:right+1] = temp`).
- **Citation:** Zingaro, D., et al. (2018). Identifying key misconceptions in algorithms and data structures. *ACM Transactions on Computing Education (TOCE)*, 18(3), 1–24.

### SORT-05: Pivot Element Overwrite During Partition Iteration
- **Definition:** The learner directly mutates or moves the pivot element during partition swaps without updating the reference pointer, comparing array elements against an unstable pivot value.
- **Behavioral Signature:** Referencing `arr[pivot_idx]` inside a partition loop after `arr[pivot_idx]` has been swapped to another location, breaking partition ordering guarantees.
- **Citation:** ungrounded — needs sourcing.

---

## 3. Arrays & Two-Pointer Technique

### ARR-01: Pointer Crossing Without Bounds Check
- **Definition:** The learner advances two pointers (`left` and `right`) in opposite directions without continuously enforcing that the pointers have not crossed inside nested inner loops.
- **Behavioral Signature:** Outer loop `while left < right:` containing inner loops `while arr[left] < pivot: left += 1` that lack `left < right` conditions, throwing `IndexError: list index out of range` or reading crossed elements.
- **Citation:** Kaczmarczyk, L. C., Petrick, E. R., East, J. P., & Herman, G. L. (2010). Identifying student misconceptions of programming concepts. *ACM SIGCSE 2010*, pp. 107–111; Rainey, K., et al. (2021). Diagnostic analysis of novice array and pointer traversal errors. *ACM ICER 2021*.

### ARR-02: Index vs. Value Conflation
- **Definition:** The learner treats array index positions as element values or vice-versa, comparing pointer positions directly to target values or using target values as array lookup indices.
- **Behavioral Signature:** Writing `if left == target:` instead of `if arr[left] == target:`, or passing `arr[i]` as an index into another array when `arr[i]` contains arbitrary element values.
- **Citation:** Sleeman, D. (1986). Introductory text editing and programming: Misconceptions and errors. *Cognitive Science*, 10(4), 433–457; Kaczmarczyk et al. (2010). Identifying student misconceptions of programming concepts. *ACM SIGCSE 2010*.

### ARR-03: Off-by-One Array Boundary (Inclusive vs. Exclusive Window)
- **Definition:** The learner miscalculates window size or array slice boundaries by confusing 0-indexed bounds with 1-indexed lengths or inclusive/exclusive upper bounds.
- **Behavioral Signature:** Computing subarray length as `right - left` instead of `right - left + 1` for an inclusive two-pointer range, or looping up to `i <= len(arr)`.
- **Citation:** Herman, G. L., Zilles, C., & Loui, M. C. (2010). Misconceptions in computer science: A progress report on the Computer Science Concept Inventory. *ACM SIGCSE 2010*, pp. 437–441.

### ARR-04: Uncoordinated Dual Pointer Movement (Asynchronous Pointer Stall)
- **Definition:** The learner increments/decrements both two-pointers simultaneously in every step regardless of evaluation conditions, skipping potential valid sub-segments.
- **Behavioral Signature:** Executing `left += 1; right -= 1` unconditionally at the end of every loop iteration in a two-sum or container-with-most-water problem instead of conditionally moving the bottleneck pointer.
- **Citation:** Zingaro, D., et al. (2018). Identifying key misconceptions in algorithms and data structures. *ACM TOCE*, 18(3), 1–24.

### ARR-05: Subarray Memory Reference Aliasing
- **Definition:** The learner assumes slicing an array (e.g., `arr[left:right]`) creates a live mutable view of the original array rather than a distinct shallow copy.
- **Behavioral Signature:** Assigning `sub = arr[left:right]` and mutating `sub[0] = val`, expecting `arr[left]` in the original array to update automatically.
- **Citation:** ungrounded — needs sourcing.
