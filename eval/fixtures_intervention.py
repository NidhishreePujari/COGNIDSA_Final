# Frozen rubric for Metric 5 (Intervention Accuracy).
#
# Part A — adaptation: CLM rows are seeded with a KNOWN severity; the frozen
# expectation is the mss_engine rubric (severity band -> pacing, depth,
# emphasis, hint_style), fixed BEFORE any run. The check goes through the
# production path: /session reads the learner's CLM state and embeds
# adaptation_context in the response.
#
# Part B — quiz targeting: (question_target, learner_scores) -> expected
# resolved misconception ID, per quiz_engine.resolve_target_misconception.
# Hand-derived from the code: use the question's target when set and valid;
# otherwise fall back to the STRONGEST tracked misconception; None when
# nothing is tracked.

PART_A = []


def _adapt(fid, learner_id, concept, seeded, expected):
    problems = {
        "recursion": "Write a recursive function factorial(n) that returns n! for n >= 0. Example: factorial(5) = 120.",
        "sorting": "Implement bubble_sort(nums) that sorts a list of integers in ascending order and returns it.",
        "arrays_two_pointer": "Implement pair_sum(nums, target) that on a sorted list returns the indices of two numbers adding up to target, or None.",
    }
    PART_A.append({
        "id": fid, "learner_id": learner_id, "concept": concept,
        "problem": problems[concept],
        "seed": seeded, "expected_adaptation": expected,
    })


_adapt("IN-01", "eval_int_high_rec", "recursion",
       {"mastery": 0.25, "misconceptions": ["REC-02"], "severity": "high",
        "confidence": 0.9, "misconception_scores": {"REC-02": 80}},
       {"severity": "high", "mss": 0.85, "pacing_multiplier": 0.5,
        "explanation_depth": "extended",
        "emphasis": ["call_stack_panel", "variable_inspector", "step_breakdown"],
        "hint_style": "scaffolded"})

_adapt("IN-02", "eval_int_high_arr", "arrays_two_pointer",
       {"mastery": 0.30, "misconceptions": ["ARR-03"], "severity": "high",
        "confidence": 0.85, "misconception_scores": {"ARR-03": 70}},
       {"severity": "high", "mss": 0.85, "pacing_multiplier": 0.5,
        "explanation_depth": "extended",
        "emphasis": ["pointer_track", "variable_inspector", "step_breakdown"],
        "hint_style": "scaffolded"})

_adapt("IN-03", "eval_int_mod_sort", "sorting",
       {"mastery": 0.55, "misconceptions": ["SORT-02"], "severity": "moderate",
        "confidence": 0.7, "misconception_scores": {"SORT-02": 45}},
       {"severity": "moderate", "mss": 0.5, "pacing_multiplier": 0.75,
        "explanation_depth": "medium",
        "emphasis": ["swap_tracker"],
        "hint_style": "guided"})

_adapt("IN-04", "eval_int_mod_rec", "recursion",
       {"mastery": 0.60, "misconceptions": ["REC-01"], "severity": "moderate",
        "confidence": 0.65, "misconception_scores": {"REC-01": 40}},
       {"severity": "moderate", "mss": 0.5, "pacing_multiplier": 0.75,
        "explanation_depth": "medium",
        "emphasis": ["call_stack_panel"],
        "hint_style": "guided"})

_adapt("IN-05", "eval_int_low_arr", "arrays_two_pointer",
       {"mastery": 0.90, "misconceptions": [], "severity": "low",
        "confidence": 0.95, "misconception_scores": {}},
       {"severity": "low", "mss": 0.2, "pacing_multiplier": 1.0,
        "explanation_depth": "brief",
        "emphasis": ["standard"],
        "hint_style": "minimal"})

_adapt("IN-06", "eval_int_low_sort", "sorting",
       {"mastery": 0.95, "misconceptions": [], "severity": "low",
        "confidence": 0.9, "misconception_scores": {}},
       {"severity": "low", "mss": 0.2, "pacing_multiplier": 1.0,
        "explanation_depth": "brief",
        "emphasis": ["standard"],
        "hint_style": "minimal"})

# ------------------------------------------------------------- Part B rubric
PART_B = [
    {"id": "IN-07", "question_target": "SORT-02",
     "learner_scores": {"SORT-01": 80, "SORT-02": 20},
     "expected": "SORT-02",
     "note": "question's own target wins over the strongest score"},
    {"id": "IN-08", "question_target": None,
     "learner_scores": {"SORT-01": 80, "SORT-02": 20},
     "expected": "SORT-01",
     "note": "no target -> strongest tracked misconception"},
    {"id": "IN-09", "question_target": "NONE",
     "learner_scores": {"ARR-03": 60, "ARR-01": 10},
     "expected": "ARR-03",
     "note": "explicit NONE target -> strongest fallback"},
    {"id": "IN-10", "question_target": None,
     "learner_scores": {},
     "expected": None,
     "note": "nothing tracked -> None"},
    {"id": "IN-11", "question_target": "REC-05",
     "learner_scores": {},
     "expected": "REC-05",
     "note": "target set with no scores -> target still wins"},
    {"id": "IN-12", "question_target": None,
     "learner_scores": {"SORT-02": 35, "SORT-01": 90, "SORT-03": 90},
     "expected": "SORT-01",
     "note": "tie at the top -> first strongest wins"},
]

INTERVENTION_CASES = {"adaptation": PART_A, "targeting": PART_B}
