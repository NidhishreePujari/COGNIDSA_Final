"""CogniDSA Adaptive Scaffolding Engine.

Expands execution traces with granular micro-frames specifically for code sections
impacted by active misconceptions (e.g. pointer movement direction, index vs value,
recursion stack progression), and dynamically scales explanation depth (brief,
medium/guided, extended/step-breakdown) according to the learner's MSS severity band.
"""

from typing import Any, Optional
import copy
import re


def scale_explanation(
    base_explanation: str,
    code: str,
    animation_type: str,
    variables: dict[str, Any],
    severity: str = "low",
    depth: str = "brief",
    misconception_id: Optional[str] = None
) -> str:
    """Scale explanation length and depth according to learner severity band."""
    sev = (severity or "low").lower()
    dep = (depth or ("extended" if sev == "high" else ("medium" if sev == "moderate" else "brief"))).lower()

    # Clean any existing badges from base explanation
    clean_base = re.sub(r"^\[.*?\]\s*", "", base_explanation).strip()
    if not clean_base:
        clean_base = f"Executed: {code.strip() if code else 'step'}"

    # 1. Low Severity (Brief): snappy, concise, no hand-holding
    if dep == "brief" or sev == "low":
        return clean_base

    # 2. Moderate Severity (Guided): Add conceptual purpose and rationale
    if dep == "medium" or sev == "moderate":
        guidance = ""
        if "pointer" in animation_type or "write_index" in code or "left" in code or "right" in code:
            guidance = " tracking the updated partition boundary."
        elif "swap" in animation_type:
            guidance = " exchanging elements into sorted relative order."
        elif "return" in animation_type or "call" in animation_type:
            guidance = " evaluating base case condition."
        return f"[Moderate MSS · Guided] {clean_base}{guidance}"

    # 3. High Severity (Extended / Step Breakdown): Deep multi-sentence explanation addressing misconceptions
    misconception_note = ""
    if misconception_id == "ARR-04" or "write_index" in code or "+=" in code:
        misconception_note = " Direction Check: Notice the pointer moves forward (+1) into the next slot, not backward."
    elif misconception_id == "ARR-02" or ("[" in code and "]" in code):
        misconception_note = " Index vs Value Check: Clarifying pointer index position versus the element value stored at that index."
    elif misconception_id == "REC-01" or "return" in code:
        misconception_note = " Stack Frame Check: Inspecting return value propagation back to the caller frame on the call stack."

    return (
        f"[High MSS · Step Breakdown] {clean_base}. "
        f"State: {format_vars_compact(variables)}.{misconception_note}"
    )


def format_vars_compact(variables: dict[str, Any], max_items: int = 4) -> str:
    """Format variable snapshot into a compact string representation."""
    if not variables:
        return "none"
    pairs = [f"{k}={v}" for k, v in sorted(variables.items())[:max_items]]
    return "{" + ", ".join(pairs) + "}"


def expand_misconception_micro_frames(
    steps: list[dict[str, Any]],
    code: str,
    adaptation_context: Optional[dict[str, Any]] = None
) -> list[dict[str, Any]]:
    """Expand execution trace into detailed micro-frames for misconception-affected steps.

    When severity is high or active misconceptions exist (e.g. ARR-04, ARR-02, REC-01),
    critical algorithmic operations (pointer shifts, swaps, recursion boundaries)
    are interpolated into multi-frame micro-steps to clearly visualize intermediate mechanics.
    """
    if not steps or not adaptation_context:
        return steps

    sev = (adaptation_context.get("severity") or "low").lower()
    misconceptions = adaptation_context.get("misconceptions") or []
    depth = adaptation_context.get("explanation_depth") or ("extended" if sev == "high" else "brief")
    primary_misc = misconceptions[0] if misconceptions else ("ARR-04" if "pointer_track" in adaptation_context.get("emphasis", []) else None)

    # Low severity without active misconceptions keeps the compact standard trace
    if sev == "low" and not misconceptions:
        # Just ensure explanations match brief depth
        scaled_steps = []
        for s in steps:
            s_copy = copy.deepcopy(s)
            s_copy["explanation"] = scale_explanation(
                s.get("explanation", ""),
                s.get("code", ""),
                s.get("animation_type", ""),
                s.get("variables", {}),
                severity="low",
                depth="brief"
            )
            scaled_steps.append(s_copy)
        return scaled_steps

    expanded_steps: list[dict[str, Any]] = []

    for idx, step in enumerate(steps):
        s_code = (step.get("code") or "").strip()
        anim = step.get("animation_type") or ""
        vars_snap = step.get("variables") or {}

        # Detect if step matches pointer movement / direction misconception (ARR-04 / arrays_two_pointer)
        is_pointer_shift = (
            anim == "pointer_move"
            or ("+=" in s_code and any(p in s_code for p in ("write", "read", "left", "right", "i", "j", "idx", "ptr")))
            or ("-=" in s_code and any(p in s_code for p in ("right", "end", "j", "ptr")))
        )

        # Detect if step matches index vs value conflation (ARR-02)
        is_array_indexing = (
            "[" in s_code and "]" in s_code and ("=" in s_code or "==" in s_code or "in" in s_code)
        )

        # Detect if step matches boundary or off-by-one misunderstanding (ARR-03)
        is_boundary_step = (
            "len(" in s_code or "range(" in s_code or "enumerate(" in s_code or "<=" in s_code or "<" in s_code
        )

        # Detect recursion stack frame transition (REC-01)
        is_recursion_frame = (
            anim in ("call", "return") or step.get("event") == "return" or "return " in s_code
        )

        should_expand = (sev == "high" or len(misconceptions) > 0) and (
            (primary_misc in ("ARR-04", None) and is_pointer_shift)
            or (primary_misc == "ARR-02" and is_array_indexing)
            or (primary_misc == "ARR-03" and (is_boundary_step or is_array_indexing))
            or (primary_misc == "REC-01" and is_recursion_frame)
        )

        if should_expand:
            # Frame 1: Micro-Frame (Inspection & Pre-Condition)
            pre_step = copy.deepcopy(step)
            pre_step["sub_step"] = "inspect"
            pre_step["animation_type"] = "pointer_inspect" if is_pointer_shift else "highlight"
            pre_step["explanation"] = scale_explanation(
                f"[Pre-Shift Inspection] Preparing pointer movement for `{s_code}`. Evaluating current boundaries.",
                s_code,
                "highlight",
                vars_snap,
                severity=sev,
                depth=depth,
                misconception_id=primary_misc
            )
            expanded_steps.append(pre_step)

            # Frame 2: Core Operation Frame
            core_step = copy.deepcopy(step)
            core_step["sub_step"] = "execute"
            core_step["explanation"] = scale_explanation(
                step.get("explanation", ""),
                s_code,
                anim,
                vars_snap,
                severity=sev,
                depth=depth,
                misconception_id=primary_misc
            )
            expanded_steps.append(core_step)

            # Frame 3: Micro-Frame (Post-Condition & Misconception Invariant Check)
            post_step = copy.deepcopy(step)
            post_step["sub_step"] = "verify_invariant"
            post_step["animation_type"] = "invariant_check"
            if is_pointer_shift:
                inv_text = f"[Invariant Check · Direction Verified] Pointer advanced forward (+1). Boundary confirmed in increasing order."
            elif is_array_indexing:
                inv_text = f"[Invariant Check · Index vs Value] Confirmed distinct role of index pointer versus target value."
            else:
                inv_text = f"[Invariant Check · Stack State] Return value calculated and passed back to caller frame."

            post_step["explanation"] = scale_explanation(
                inv_text,
                s_code,
                "invariant_check",
                vars_snap,
                severity=sev,
                depth=depth,
                misconception_id=primary_misc
            )
            expanded_steps.append(post_step)
        else:
            # Regular step scaled to severity explanation depth
            step_copy = copy.deepcopy(step)
            step_copy["explanation"] = scale_explanation(
                step.get("explanation", ""),
                s_code,
                anim,
                vars_snap,
                severity=sev,
                depth=depth,
                misconception_id=primary_misc
            )
            expanded_steps.append(step_copy)

    # Re-index all steps continuously from 1 to N
    for i, s in enumerate(expanded_steps, 1):
        s["step"] = i

    return expanded_steps
