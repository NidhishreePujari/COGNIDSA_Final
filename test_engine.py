"""CogniDSA Test Phase Engine — sandboxed evaluation of learner code.

This module powers the post-visualization coding test. The learner submits a
Python solution for a generated sibling problem; we run it against a suite of
five test cases (two public, three hidden) with:

* an AST safety gate (``dsa_visualizer.safety.check_code_safety``),
* a per-case wall-clock + trace-event budget (Windows-safe: no signals, the
  guard lives inside a ``sys.settrace`` callback, mirroring ``tracer.py``),
* output normalization so trivial representation differences (tuples vs lists,
``1`` vs ``1.0``) never fail a case.

Suite persistence lives in the same SQLite database as the CLM (a new
``test_suites`` table). Diagnostics (LLM misconception analysis, evidence
logging) happen at the server layer; this module only runs code and stores /
serves suites.
"""

from __future__ import annotations

import io
import json
import math
import sqlite3
import sys
import time
import traceback
import uuid
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from clm_store import DEFAULT_DB_PATH

try:
    from dsa_visualizer.safety import check_code_safety
except ImportError:  # pragma: no cover - fallback when root dir is the import root
    from src.dsa_visualizer.safety import check_code_safety

# Limits applied to every submitted run. They mirror the philosophy of
# ``tracer.py`` (event budget against infinite loops) but are far more generous
# because real learner solutions may legitimately loop many times.
CASE_TIME_LIMIT_S = 2.5
MAX_EVENTS_PER_CASE = 200_000
TIME_CHECK_INTERVAL_EVENTS = 256
MAX_OUTPUT_CHARS = 20_000

MAX_SCORED_SUBMISSIONS = 3
EXPECTED_PUBLIC_CASES = 2
EXPECTED_TOTAL_CASES = 5


class CaseTimeout(RuntimeError):
    """Raised inside the trace guard when a case exceeds its time budget."""


# ----------------------------------------------------------------------------
# Safe execution
# ----------------------------------------------------------------------------

def _make_trace_guard(deadline: float, error_sink: dict[str, BaseException]) -> Callable:
    """Build a ``sys.settrace`` callback enforcing time + event budgets."""
    state = {"events": 0}

    def guard(frame, event, arg):
        state["events"] += 1
        if state["events"] % TIME_CHECK_INTERVAL_EVENTS == 0:
            if state["events"] > MAX_EVENTS_PER_CASE:
                error_sink["error"] = RuntimeError(
                    "Execution step limit exceeded (possible infinite loop)."
                )
                raise CaseTimeout("step limit exceeded")
            if time.monotonic() > deadline:
                error_sink["error"] = RuntimeError(
                    f"Execution exceeded the {CASE_TIME_LIMIT_S:.0f}s time limit."
                )
                raise CaseTimeout("time limit exceeded")
        return guard

    return guard


def _outputs_match(actual: Any, expected: Any) -> bool:
    """Compare learner output with the expected value, tolerating representations."""
    def norm(value: Any) -> Any:
        if isinstance(value, tuple):
            value = list(value)
        if isinstance(value, list):
            return [norm(v) for v in value]
        if isinstance(value, dict):
            return {str(k): norm(v) for k, v in value.items()}
        if isinstance(value, set):
            return sorted(repr(norm(v)) for v in value)
        return value

    a, e = norm(actual), norm(expected)

    if isinstance(a, bool) != isinstance(e, bool):
        return False
    if isinstance(a, bool) or isinstance(e, bool):
        return a == e
    if isinstance(a, (int, float)) and isinstance(e, (int, float)):
        return math.isclose(float(a), float(e), rel_tol=1e-9, abs_tol=1e-9)
    if type(a) is list and type(e) is list:
        return len(a) == len(e) and all(_outputs_match(x, y) for x, y in zip(a, e))
    if isinstance(a, dict) and isinstance(e, dict):
        return a.keys() == e.keys() and all(_outputs_match(a[k], e[k]) for k in a)
    try:
        return a == e
    except Exception:
        return repr(a) == repr(e)


def _find_entry_callable(
    namespace: dict[str, Any],
    entry_function: Optional[str],
) -> tuple[Optional[Callable], str]:
    """Locate the target callable for evaluation."""
    if entry_function:
        fn = namespace.get(entry_function)
        if callable(fn):
            return fn, entry_function

    candidates = [
        (name, value)
        for name, value in namespace.items()
        if callable(value)
        and not name.startswith("__")
        and getattr(value, "__module__", None) != "builtins"
        and type(value).__name__ == "function"
    ]
    if candidates:
        name, fn = candidates[-1]
        return fn, name
    return None, ""


def run_test_case(
    code: str,
    entry_function: Optional[str],
    args: list[Any],
) -> dict[str, Any]:
    """Execute ``code`` once in a fresh namespace and call the entry function.

    Returns ``{ok, value, output, error}`` where ``error`` is a friendly
    message or ``None``.
    """
    result: dict[str, Any] = {"ok": False, "value": None, "output": "", "error": None}

    try:
        compiled = compile(code, "<learner_code>", "exec")
    except SyntaxError as exc:
        result["error"] = f"SyntaxError: {exc.msg} (line {exc.lineno})"
        return result

    namespace: dict[str, Any] = {"__name__": "__main__"}
    stdout_capture = io.StringIO()
    error_sink: dict[str, BaseException] = {}
    previous_trace = sys.gettrace()
    previous_stdout = sys.stdout
    sys.stdout = stdout_capture
    sys.settrace(_make_trace_guard(time.monotonic() + CASE_TIME_LIMIT_S, error_sink))
    try:
        exec(compiled, namespace)  # noqa: S102 - gated upstream by check_code_safety
        fn, used_name = _find_entry_callable(namespace, entry_function)
        if fn is None:
            raise RuntimeError(f"No function named '{entry_function or '<solution function>'}' defined.")
        result["value"] = fn(*args) if args else fn()
        result["ok"] = True
    except CaseTimeout:
        result["ok"] = False
        err = error_sink.get("error")
        result["error"] = str(err) if err else "Execution timed out."
    except RecursionError as exc:
        result["ok"] = False
        result["error"] = f"RecursionError: recursion depth too high (possible missing base case)."
    except KeyboardInterrupt:
        raise
    except BaseException as exc:  # learner code may raise anything
        result["ok"] = False
        first = traceback.format_exception_only(type(exc), exc)[0].strip()
        tb = traceback.format_exc(limit=2)
        result["error"] = f"{first}\n{tb}" if len(tb) < 1600 else first
    finally:
        sys.settrace(previous_trace)
        sys.stdout = previous_stdout

    output = stdout_capture.getvalue()
    if len(output) > MAX_OUTPUT_CHARS:
        output = output[:MAX_OUTPUT_CHARS] + "\n… (output truncated)"
    result["output"] = output
    return result


# ----------------------------------------------------------------------------
# Suite persistence (same SQLite database as the CLM)
# ----------------------------------------------------------------------------

def init_test_db(db_path: str = DEFAULT_DB_PATH) -> None:
    """Create the ``test_suites`` table if needed."""
    db_file = Path(db_path)
    if db_file.parent and str(db_file.parent) != ".":
        db_file.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS test_suites (
                suite_id TEXT PRIMARY KEY,
                learner_id TEXT NOT NULL,
                concept TEXT NOT NULL,
                source_problem TEXT NOT NULL,
                suite_json TEXT NOT NULL,
                submissions INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP NOT NULL
            );
        """)
        conn.commit()


def save_suite(
    suite: dict[str, Any],
    learner_id: str,
    concept: str,
    source_problem: str,
    db_path: str = DEFAULT_DB_PATH,
) -> str:
    """Persist a fresh test suite and return its id."""
    init_test_db(db_path)
    suite_id = f"suite_{uuid.uuid4().hex[:10]}"
    row = (suite_id, learner_id or "", concept or "", source_problem,
           json.dumps(suite), 0, datetime.now(timezone.utc).isoformat())
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO test_suites VALUES (?, ?, ?, ?, ?, ?, ?)", row
        )
        conn.commit()
    return suite_id


def load_suite(suite_id: str, db_path: str = DEFAULT_DB_PATH) -> Optional[dict[str, Any]]:
    """Return ``{suite_id, learner_id, concept, source_problem, suite, submissions}``."""
    init_test_db(db_path)
    with sqlite3.connect(db_path) as conn:
        cursor = conn.execute(
            """
            SELECT suite_id, learner_id, concept, source_problem, suite_json, submissions
            FROM test_suites WHERE suite_id = ?
            """,
            (suite_id,),
        )
        row = cursor.fetchone()
    if not row:
        return None
    try:
        suite = json.loads(row[4])
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    return {
        "suite_id": row[0],
        "learner_id": row[1],
        "concept": row[2],
        "source_problem": row[3],
        "suite": suite,
        "submissions": int(row[5] or 0),
    }


def register_submission(suite_id: str, db_path: str = DEFAULT_DB_PATH) -> None:
    """Increment the scored-submission counter for a suite."""
    init_test_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE test_suites SET submissions = submissions + 1 WHERE suite_id = ?",
            (suite_id,),
        )
        conn.commit()


# ----------------------------------------------------------------------------
# Suite structure helpers
# ----------------------------------------------------------------------------

def normalize_suite(raw: dict[str, Any]) -> dict[str, Any]:
    """Coerce an LLM/generated suite into a canonical shape.

    Canonical shape: exactly ``EXPECTED_TOTAL_CASES`` cases, of which the first
    ``EXPECTED_PUBLIC_CASES`` are public, each case ``{name, input, expected,
    hidden}``; problem metadata + entry function + starter code.
    """
    cases = raw.get("cases") if isinstance(raw.get("cases"), list) else []
    clean: list[dict[str, Any]] = []
    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            continue
        args = case.get("input", [])
        if isinstance(args, (str, int, float, bool)) or args is None:
            args = [args]
        if not isinstance(args, list):
            args = list(args)
        clean.append({
            "name": str(case.get("name") or f"Case {len(clean) + 1}"),
            "input": args,
            "expected": case.get("expected"),
            "hidden": bool(case.get("hidden", idx >= EXPECTED_PUBLIC_CASES)),
            "explanation": str(case.get("explanation") or "").strip(),
        })
        if len(clean) >= EXPECTED_TOTAL_CASES:
            break

    # Exactly 2 public / 3 hidden, enforcing ordering.
    clean = clean[:EXPECTED_TOTAL_CASES]
    while len(clean) < EXPECTED_TOTAL_CASES:
        clean.append({
            "name": f"Case {len(clean) + 1}",
            "input": [],
            "expected": None,
            "hidden": len(clean) >= EXPECTED_PUBLIC_CASES,
            "explanation": "",
        })
    for idx, case in enumerate(clean):
        case["hidden"] = idx >= EXPECTED_PUBLIC_CASES

    raw["cases"] = clean
    raw.setdefault("entry_function", "")
    raw.setdefault("starter_code", "")
    raw.setdefault("reference_code", "")
    raw.setdefault("problem", "")
    raw.setdefault("title", "")
    raw["public_count"] = EXPECTED_PUBLIC_CASES
    raw["total_count"] = EXPECTED_TOTAL_CASES
    return raw


def validate_reference(suite: dict[str, Any]) -> bool:
    """Ensure the suite is runnable and self-consistent for all 5 cases.

    The reference solution is authoritative: whenever executing it succeeds,
    the recorded expected value is re-set to the reference's actual output so
    generated data/expectation drift can never fail a learner unfairly.
    """
    reference = suite.get("reference_code") or ""
    if not reference.strip():
        return False

    for case in suite.get("cases", []):
        run = run_test_case(reference, suite.get("entry_function"), case.get("input", []))
        if run["ok"]:
            case["expected"] = run["value"]
        elif not _outputs_match(run["value"], case.get("expected")) and run["error"]:
            # Reference itself fails this case: the suite is invalid.
            return False
    return True


def verify_reference_outputs(suite: dict[str, Any]) -> bool:
    """Alias kept for readability in tests; same as :func:`validate_reference`."""
    return validate_reference(suite)


# ----------------------------------------------------------------------------
# Learner-side evaluation
# ----------------------------------------------------------------------------

def evaluate_submission(
    code: str,
    suite: dict[str, Any],
    entry_function: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Run learner code against every case.

    Each result: ``{index, name, passed, actual, output, error}``. Hidden-case
    scrubbing (making sure inputs/expectations are never included for hidden
    cases) is applied by :func:`scrub_results_for_client`.
    """
    entry = entry_function if entry_function is not None else suite.get("entry_function")
    results: list[dict[str, Any]] = []
    for idx, case in enumerate(suite.get("cases", [])):
        run = run_test_case(code, entry, case.get("input", []))
        passed = run["ok"] and _outputs_match(run.get("value"), case.get("expected"))
        results.append({
            "index": idx,
            "name": case.get("name"),
            "visible": not case.get("hidden", False),
            "passed": bool(passed),
            "actual": run.get("value") if run["ok"] or run.get("error") else None,
            "output": run.get("output", ""),
            "error": run.get("error"),
        })
    return results


def scrub_results_for_client(results: list[dict[str, Any]], suite: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the client-facing view of results, with LeetCode-style reveals.

    Public cases always keep ``input`` / ``expected`` details. Hidden cases
    follow the LeetCode pattern:

    * The FIRST failing hidden case is revealed in full (``reveal="failure"``)
      so the learner sees exactly which case broke and why — input, expected
      and actual. Later hidden failures stay sealed: seeing every failing
      input would hand over the whole hidden suite.
    * When EVERY case passed, all hidden cases become click-to-reveal
      (``reveal="pass"``): the learner may inspect what they were tested
      against, after earning the pass.
    * In every other situation hidden cases stay sealed — verdict only.
    """
    cases = suite.get("cases", [])
    all_passed = all(bool(r.get("passed")) for r in results)
    first_hidden_failure = next(
        (
            r.get("index")
            for r in results
            if not r.get("visible") and not r.get("passed")
        ),
        None,
    )
    client: list[dict[str, Any]] = []
    for result in results:
        idx = result.get("index", 0)
        case = cases[idx] if idx < len(cases) else {}
        entry: dict[str, Any] = {
            "index": idx,
            "name": result.get("name") or case.get("name"),
            "visible": bool(result.get("visible")),
            "passed": bool(result.get("passed")),
        }
        if entry["visible"]:
            entry["input"] = case.get("input", [])
            entry["expected"] = case.get("expected")
            entry["actual"] = result.get("actual")
        elif idx == first_hidden_failure:
            # The one failing hidden case the learner is allowed to see.
            entry["reveal"] = "failure"
            entry["input"] = case.get("input", [])
            entry["expected"] = case.get("expected")
            entry["actual"] = result.get("actual")
        elif all_passed:
            # Full pass: hidden cases may be inspected on click.
            entry["reveal"] = "pass"
            entry["input"] = case.get("input", [])
            entry["expected"] = case.get("expected")
            entry["actual"] = result.get("actual")
        entry["output"] = result.get("output", "")
        if result.get("error"):
            entry["error"] = result.get("error")
        client.append(entry)
    return client


def check_submission_safety(code: str) -> list[str]:
    """Shortcut to the AST safety gate used for every submission."""
    return check_code_safety(code)


# ----------------------------------------------------------------------------
# Offline fallback suites (used when the LLM cannot generate a sibling problem)
# ----------------------------------------------------------------------------

# Reference solutions gain nothing from imports; everything needed is builtin.
FALLBACK_TEMPLATES: dict[str, dict[str, Any]] = {
    "recursion": {
        "title": "Recursive integer power",
        "problem": (
            "Compute base raised to a non-negative integer exponent using recursion. "
            "Implement power(base, exp) where exp >= 0. "
            "Example: power(2, 10) -> 1024, power(5, 0) -> 1."
        ),
        "entry_function": "power",
        "starter_code": (
            "# Compute base ** exp recursively (no built-in pow or **, use recursion).\n"
            "def power(base, exp):\n"
            "    # Base case: anything to the power of 0 is 1\n"
            "    # Recursive case: base * power(base, exp - 1)\n"
            "    pass\n"
        ),
        "reference_code": (
            "def power(base, exp):\n"
            "    if exp == 0:\n"
            "        return 1\n"
            "    return base * power(base, exp - 1)\n"
        ),
        "cases": [
            {"name": "Case 1 (visible)", "input": [2, 10], "expected": 1024, "hidden": False,
             "explanation": "Each recursive call reduces the exponent by one, so ten levels of doubling the accumulated product yield 2^10 = 1024."},
            {"name": "Case 2 (visible)", "input": [5, 0], "expected": 1, "hidden": False,
             "explanation": "By the base case, anything raised to the power 0 is 1 — the recursion stops immediately without multiplying."},
            {"name": "Case 3 (hidden)", "input": [3, 4], "expected": 81, "hidden": True},
            {"name": "Case 4 (hidden)", "input": [1, 100], "expected": 1, "hidden": True},
            {"name": "Case 5 (hidden)", "input": [2, 1], "expected": 2, "hidden": True},
        ],
    },
    "sorting": {
        "title": "Bubble sort a list",
        "problem": (
            "Sort a list of integers in ascending order using bubble sort and return the "
            "sorted list. Implement sort_list(nums). "
            "Example: [3, 1, 2] -> [1, 2, 3]."
        ),
        "entry_function": "sort_list",
        "starter_code": (
            "# Sort nums in ascending order with bubble sort and return it.\n"
            "def sort_list(nums):\n"
            "    # Outer loop over passes\n"
            "    # Inner loop compares neighbours and swaps when out of order\n"
            "    pass\n"
        ),
        "reference_code": (
            "def sort_list(nums):\n"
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
            "    return nums\n"
        ),
        "cases": [
            {"name": "Case 1 (visible)", "input": [[3, 1, 2]], "expected": [1, 2, 3], "hidden": False,
             "explanation": "Two adjacent swaps are enough: 3 bubbles to the end, then 1 and 2 fall into order."},
            {"name": "Case 2 (visible)", "input": [[5, 4, 3, 2, 1]], "expected": [1, 2, 3, 4, 5], "hidden": False,
             "explanation": "A fully reversed list is the worst case — every neighbouring pair is out of order, so every comparison swaps."},
            {"name": "Case 3 (hidden)", "input": [[2, 2, 1]], "expected": [1, 2, 2], "hidden": True},
            {"name": "Case 4 (hidden)", "input": [[7]], "expected": [7], "hidden": True},
            {"name": "Case 5 (hidden)", "input": [[-1, 8, 0]], "expected": [-1, 0, 8], "hidden": True},
        ],
    },
    "arrays_two_pointer": {
        "title": "Two-pointer palindrome check",
        "problem": (
            "Check whether a string is a palindrome using two pointers moving from both "
            "ends towards the middle. Implement is_palindrome(s). "
            "Example: 'level' -> True, 'test' -> False."
        ),
        "entry_function": "is_palindrome",
        "starter_code": (
            "# Return True when s reads the same forwards and backwards.\n"
            "def is_palindrome(s):\n"
            "    # Left pointer starts at 0, right pointer at len(s) - 1\n"
            "    # Move pointers towards each other and compare\n"
            "    pass\n"
        ),
        "reference_code": (
            "def is_palindrome(s):\n"
            "    i, j = 0, len(s) - 1\n"
            "    while i < j:\n"
            "        if s[i] != s[j]:\n"
            "            return False\n"
            "        i += 1\n"
            "        j -= 1\n"
            "    return True\n"
        ),
        "cases": [
            {"name": "Case 1 (visible)", "input": ["level"], "expected": True, "hidden": False,
             "explanation": "The mirrored characters pair up letter by letter until the pointers cross, so the word reads the same both ways."},
            {"name": "Case 2 (visible)", "input": ["test"], "expected": False, "hidden": False,
             "explanation": "The first and last characters ('t' vs 't') match, but 'e' vs 's' do not — the pointers return False before crossing."},
            {"name": "Case 3 (hidden)", "input": ["a"], "expected": True, "hidden": True},
            {"name": "Case 4 (hidden)", "input": ["abcba"], "expected": True, "hidden": True},
            {"name": "Case 5 (hidden)", "input": ["abca"], "expected": False, "hidden": True},
        ],
    },
}


def fallback_suite(concept: Optional[str]) -> dict[str, Any]:
    """Deterministic, hand-verified suite for a concept, used when LLM generation fails."""
    template = FALLBACK_TEMPLATES.get((concept or "").strip()) or FALLBACK_TEMPLATES["recursion"]
    return normalize_suite({
        "title": template["title"],
        "problem": template["problem"],
        "entry_function": template["entry_function"],
        "starter_code": template["starter_code"],
        "reference_code": template["reference_code"],
        "cases": [dict(case) for case in template["cases"]],
        "model_used": "offline_template",
        "offline": True,
    })


__all__ = [
    "CaseTimeout",
    "CASE_TIME_LIMIT_S",
    "MAX_SCORED_SUBMISSIONS",
    "EXPECTED_PUBLIC_CASES",
    "EXPECTED_TOTAL_CASES",
    "init_test_db",
    "save_suite",
    "load_suite",
    "register_submission",
    "normalize_suite",
    "validate_reference",
    "run_test_case",
    "evaluate_submission",
    "scrub_results_for_client",
    "check_submission_safety",
]
