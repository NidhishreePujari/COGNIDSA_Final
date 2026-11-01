"""CogniDSA Phase 9 — Expanded Simulated Learner Personas Generator.

Generates synthetic evidence streams for 15 distinct learner personas across
3 algorithm families (recursion, sorting, arrays/two-pointer), grounded in Phase 1 taxonomy.
"""

from datetime import datetime, timezone
from typing import Any

from evidence_logger import (
    log_chat_confusion,
    log_code_error,
    log_quiz_error,
    log_viz_hesitation,
    update_clm_from_evidence
)


def _gen_persona(
    persona_name: str,
    learner_id: str,
    concept: str,
    expected_severity: str,
    code_errors: list[dict],
    chat_confusions: list[dict],
    viz_hesitations: list[dict],
    db_path: str
) -> dict[str, Any]:
    """Helper to generate evidence and update CLM for a persona."""
    for ce in code_errors:
        log_code_error(
            learner_id=learner_id,
            concept=concept,
            misconception_id=ce.get("misconception_id"),
            error_signature=ce.get("signature", "Error signature"),
            retry_count=ce.get("retry_count", 1),
            db_path=db_path
        )

    for cc in chat_confusions:
        log_chat_confusion(
            learner_id=learner_id,
            concept=concept,
            message_id=cc.get("message_id", "msg_001"),
            user_prompt=cc.get("user_prompt", "Confusion question"),
            confusion_category=cc.get("category", "conceptual_gap"),
            misconception_id=cc.get("misconception_id"),
            sentiment_score=cc.get("sentiment_score", -0.5),
            is_resolved=cc.get("is_resolved", False),
            step_index=cc.get("step_index", 1),
            db_path=db_path
        )

    for vh in viz_hesitations:
        log_viz_hesitation(
            learner_id=learner_id,
            concept=concept,
            event_type=vh.get("event_type", "pause"),
            step_index=vh.get("step_index", 1),
            dwell_time_ms=vh.get("dwell_time_ms", 3500),
            misconception_id=vh.get("misconception_id"),
            interaction_sequence=vh.get("sequence", ["step", "pause"]),
            db_path=db_path
        )

    clm_record = update_clm_from_evidence(learner_id, concept, db_path=db_path)
    return {
        "persona_name": persona_name,
        "learner_id": learner_id,
        "concept": concept,
        "expected_severity": expected_severity,
        "clm_record": clm_record
    }


# --- RECURSION FAMILY (5 Personas) ---

def rec_high_severity(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="rec_high_severity",
        learner_id="learner_high_rec",
        concept="recursion",
        expected_severity="high",
        code_errors=[
            {"misconception_id": "REC-01", "signature": "RecursionError: depth exceeded", "retry_count": 4},
            {"misconception_id": "REC-02", "signature": "TypeError: NoneType returned", "retry_count": 3}
        ],
        chat_confusions=[
            {"misconception_id": "REC-01", "user_prompt": "Why does recursion stack overflow?", "sentiment_score": -0.85}
        ],
        viz_hesitations=[
            {"misconception_id": "REC-01", "dwell_time_ms": 7000, "event_type": "pause"}
        ],
        db_path=db_path
    )


def rec_moderate_severity(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="rec_moderate_severity",
        learner_id="learner_rec_mod",
        concept="recursion",
        expected_severity="moderate",
        code_errors=[
            {"misconception_id": "REC-03", "signature": "Base case condition off-by-one", "retry_count": 2}
        ],
        chat_confusions=[
            {"misconception_id": "REC-03", "user_prompt": "Should base case be n==0 or n==1?", "sentiment_score": -0.45}
        ],
        viz_hesitations=[
            {"misconception_id": "REC-03", "dwell_time_ms": 3800, "event_type": "step_back"}
        ],
        db_path=db_path
    )


def rec_low_severity(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="rec_low_severity",
        learner_id="learner_rec_low",
        concept="recursion",
        expected_severity="low",
        code_errors=[
            {"misconception_id": "REC-04", "signature": "Minor syntax print issue", "retry_count": 1}
        ],
        chat_confusions=[
            {"misconception_id": "REC-04", "user_prompt": "Quick clarification on print position", "is_resolved": True, "sentiment_score": -0.10}
        ],
        viz_hesitations=[
            {"dwell_time_ms": 1200, "event_type": "step"}
        ],
        db_path=db_path
    )


def rec_control_clean(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="rec_control_clean",
        learner_id="learner_ctrl_clean",
        concept="recursion",
        expected_severity="low",
        code_errors=[],
        chat_confusions=[],
        viz_hesitations=[{"dwell_time_ms": 800, "event_type": "step"}],
        db_path=db_path
    )


def rec_persistent_high(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="rec_persistent_high",
        learner_id="learner_rec_persist",
        concept="recursion",
        expected_severity="high",
        code_errors=[
            {"misconception_id": "REC-01", "signature": "Infinite recursion loop", "retry_count": 5},
            {"misconception_id": "REC-05", "signature": "Multiple recursive call state corruption", "retry_count": 4}
        ],
        chat_confusions=[
            {"misconception_id": "REC-01", "user_prompt": "Why does n negative fail?", "sentiment_score": -0.90}
        ],
        viz_hesitations=[
            {"misconception_id": "REC-05", "dwell_time_ms": 8500, "event_type": "pause"}
        ],
        db_path=db_path
    )


# --- SORTING FAMILY (5 Personas) ---

def sort_high_severity(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="sort_high_severity",
        learner_id="learner_sort_high",
        concept="sorting",
        expected_severity="high",
        code_errors=[
            {"misconception_id": "SORT-01", "signature": "Off-by-one outer loop bound", "retry_count": 4},
            {"misconception_id": "SORT-02", "signature": "In-place partition overwrite", "retry_count": 3}
        ],
        chat_confusions=[
            {"misconception_id": "SORT-01", "user_prompt": "Why does quicksort overwrite pivot?", "sentiment_score": -0.85}
        ],
        viz_hesitations=[
            {"misconception_id": "SORT-02", "dwell_time_ms": 6800, "event_type": "pause"}
        ],
        db_path=db_path
    )


def sort_moderate_severity(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="sort_moderate_severity",
        learner_id="learner_sort_mod",
        concept="sorting",
        expected_severity="moderate",
        code_errors=[
            {"misconception_id": "SORT-03", "signature": "Pivot index not swapped at end", "retry_count": 2}
        ],
        chat_confusions=[
            {"misconception_id": "SORT-03", "user_prompt": "Where do I swap pivot?", "sentiment_score": -0.40}
        ],
        viz_hesitations=[
            {"misconception_id": "SORT-03", "dwell_time_ms": 3600, "event_type": "step_back"}
        ],
        db_path=db_path
    )


def sort_low_severity(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="sort_low_severity",
        learner_id="learner_low_sort",
        concept="sorting",
        expected_severity="low",
        code_errors=[
            {"misconception_id": "SORT-01", "signature": "Minor off-by-one boundary", "retry_count": 1}
        ],
        chat_confusions=[
            {"misconception_id": "SORT-01", "user_prompt": "Is inner loop bound exclusive or inclusive?", "is_resolved": True, "sentiment_score": -0.10}
        ],
        viz_hesitations=[
            {"dwell_time_ms": 1200, "event_type": "pause"}
        ],
        db_path=db_path
    )


def sort_control_clean(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="sort_control_clean",
        learner_id="learner_sort_ctrl",
        concept="sorting",
        expected_severity="low",
        code_errors=[],
        chat_confusions=[],
        viz_hesitations=[{"dwell_time_ms": 700, "event_type": "step"}],
        db_path=db_path
    )


def sort_persistent_high(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="sort_persistent_high",
        learner_id="learner_sort_persist",
        concept="sorting",
        expected_severity="high",
        code_errors=[
            {"misconception_id": "SORT-01", "signature": "Partition loop infinite recursion", "retry_count": 4},
            {"misconception_id": "SORT-05", "signature": "Merge step array index collision", "retry_count": 4}
        ],
        chat_confusions=[
            {"misconception_id": "SORT-05", "user_prompt": "Merge sort memory leak error", "sentiment_score": -0.80}
        ],
        viz_hesitations=[
            {"misconception_id": "SORT-01", "dwell_time_ms": 7200, "event_type": "pause"}
        ],
        db_path=db_path
    )


# --- ARRAYS / TWO-POINTER FAMILY (5 Personas) ---

def ptr_high_severity(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="ptr_high_severity",
        learner_id="learner_ptr_high",
        concept="arrays_two_pointer",
        expected_severity="high",
        code_errors=[
            {"misconception_id": "ARR-01", "signature": "IndexError: pointer crossed bounds", "retry_count": 4},
            {"misconception_id": "ARR-02", "signature": "Infinite loop left <= right", "retry_count": 3}
        ],
        chat_confusions=[
            {"misconception_id": "ARR-01", "user_prompt": "Why does left pointer cross right without stopping?", "sentiment_score": -0.85}
        ],
        viz_hesitations=[
            {"misconception_id": "ARR-02", "dwell_time_ms": 6900, "event_type": "pause"}
        ],
        db_path=db_path
    )


def ptr_moderate_severity(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="ptr_moderate_severity",
        learner_id="learner_mod_ptr",
        concept="arrays_two_pointer",
        expected_severity="moderate",
        code_errors=[
            {"misconception_id": "ARR-03", "signature": "Duplicate element skipping missing", "retry_count": 2}
        ],
        chat_confusions=[
            {"misconception_id": "ARR-03", "user_prompt": "How to skip duplicates in 3Sum?", "sentiment_score": -0.40}
        ],
        viz_hesitations=[
            {"misconception_id": "ARR-03", "dwell_time_ms": 3400, "event_type": "step_back"}
        ],
        db_path=db_path
    )


def ptr_low_severity(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="ptr_low_severity",
        learner_id="learner_ptr_low",
        concept="arrays_two_pointer",
        expected_severity="low",
        code_errors=[
            {"misconception_id": "ARR-04", "signature": "Minor off-by-one right initial index", "retry_count": 1}
        ],
        chat_confusions=[
            {"misconception_id": "ARR-04", "user_prompt": "Is right = len(nums)-1?", "is_resolved": True, "sentiment_score": -0.10}
        ],
        viz_hesitations=[
            {"dwell_time_ms": 1000, "event_type": "step"}
        ],
        db_path=db_path
    )


def ptr_control_clean(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="ptr_control_clean",
        learner_id="learner_ptr_ctrl",
        concept="arrays_two_pointer",
        expected_severity="low",
        code_errors=[],
        chat_confusions=[],
        viz_hesitations=[{"dwell_time_ms": 650, "event_type": "step"}],
        db_path=db_path
    )


def ptr_persistent_high(db_path: str) -> dict[str, Any]:
    return _gen_persona(
        persona_name="ptr_persistent_high",
        learner_id="learner_ptr_persist",
        concept="arrays_two_pointer",
        expected_severity="high",
        code_errors=[
            {"misconception_id": "ARR-01", "signature": "IndexError out of bounds", "retry_count": 5},
            {"misconception_id": "ARR-05", "signature": "Fast/slow pointer step imbalance", "retry_count": 4}
        ],
        chat_confusions=[
            {"misconception_id": "ARR-05", "user_prompt": "Fast pointer NoneType attribute error", "sentiment_score": -0.80}
        ],
        viz_hesitations=[
            {"misconception_id": "ARR-01", "dwell_time_ms": 7500, "event_type": "pause"}
        ],
        db_path=db_path
    )


ALL_PERSONA_GENERATORS = [
    rec_high_severity,
    rec_moderate_severity,
    rec_low_severity,
    rec_control_clean,
    rec_persistent_high,
    sort_high_severity,
    sort_moderate_severity,
    sort_low_severity,
    sort_control_clean,
    sort_persistent_high,
    ptr_high_severity,
    ptr_moderate_severity,
    ptr_low_severity,
    ptr_control_clean,
    ptr_persistent_high
]


def generate_all_personas(db_path: str) -> list[dict[str, Any]]:
    """Generate evidence streams for all 15 personas in the specified database."""
    results = []
    for gen in ALL_PERSONA_GENERATORS:
        res = gen(db_path)
        if isinstance(res, list):
            results.extend(res)
        else:
            results.append(res)
    return results


# Backward-compatibility aliases for test_simulation.py
high_recursion_misconception = rec_high_severity
moderate_pointer_misconception = ptr_moderate_severity
low_sorting_misconception = sort_low_severity
control_no_misconception = rec_control_clean

def mixed_multi_concept(db_path: str) -> list[dict[str, Any]]:
    return [rec_high_severity(db_path), ptr_moderate_severity(db_path)]


