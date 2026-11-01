"""Per-step natural-language explanations.

One LLM call for the whole (classified) trace. The model is asked to return a
JSON array aligned to step indices; we validate it and fall back to a generic
templated sentence for any step the LLM output does not cover.

No markup/styling is ever produced here - only plain explanatory text.
"""

import json
import re

from dsa_visualizer.llm import LLMUnavailableError, ask_llm

# Upper bounds so one call stays fast and cheap even for long traces.
MAX_EXPLAIN_STEPS = 50
MAX_PROMPT_CHARS = 8000

_SYSTEM = """You are an expert computer-science educator. You explain an algorithm's
execution line by line. For every step of the trace you are given, write exactly ONE
short, specific, beginner-friendly sentence (10-25 words) describing what just happened
and why, using the real variable names and values from the trace. Tie each sentence to
the step's animation type (swap / pointer_move / allocate / append / pop / dict_update /
highlight). Never write code. Never write prose outside the JSON response."""

_USER = """PROBLEM:
{problem}

PYTHON CODE:
{code}

EXECUTION TRACE (each line is: [step index] source line | animation type | details | variables):
{trace}

Respond with ONLY a JSON array of strings - one string per step, in the same order as the
steps above. Element i is the explanation for step i. The array MUST have exactly {count}
elements. No markdown, no text outside the JSON array."""


# --------------------------------------------------------------------------- #
# Fallback (no LLM) explanations                                              #
# --------------------------------------------------------------------------- #

def _fallback_for_step(step: dict) -> str:
    """A generic, templated explanation for one step."""
    anim = step.get("animation_type")
    if anim == "swap":
        arr = step.get("array")
        i, j = (step.get("indices") or [None, None])
        return f"Swapped {arr}[{i}] and {arr}[{j}]."
    if anim == "pointer_move":
        return (
            f"{step.get('variable')} moved from {step.get('old_value')} "
            f"to {step.get('new_value')}."
        )
    if anim == "allocate":
        return f"Allocated variable {step.get('variable')}."
    if anim == "append":
        return f"Appended {step.get('value')} to {step.get('array')} at index {step.get('index')}."
    if anim == "pop":
        return f"Popped {step.get('value')} from {step.get('array')} at index {step.get('index')}."
    if anim == "dict_update":
        action = step.get("action")
        verb = {"add": "added", "remove": "removed", "change": "changed"}.get(action, "changed")
        return f"{step.get('dict_var')}[{step.get('key')}] was {verb}."
    return f"Line {step.get('line')} executed."


def fallback_explanations(steps: list) -> list:
    """Build fallback explanations for every step."""
    return [f"Line {s.get('line')}: {_fallback_for_step(s)}" for s in steps]


# --------------------------------------------------------------------------- #
# Compact trace rendering for the prompt                                       #
# --------------------------------------------------------------------------- #

def _compact_vars(variables: dict, limit: int = 6, value_len: int = 30) -> str:
    if not variables:
        return "{}"
    parts = []
    for key in sorted(variables)[:limit]:
        value = str(variables[key])
        if len(value) > value_len:
            value = value[:value_len] + "..."
        parts.append(f"{key}={value}")
    return "{" + ", ".join(parts) + "}"


def _compact_step(index: int, step: dict) -> str:
    anim = step.get("animation_type")
    detail = ""
    if anim == "swap":
        arr = step.get("array")
        i, j = (step.get("indices") or [None, None])
        detail = f" swap {arr}[{i}]<->{arr}[{j}]"
    elif anim == "pointer_move":
        detail = f" {step.get('variable')}: {step.get('old_value')}->{step.get('new_value')}"
    elif anim == "allocate":
        detail = f" new={step.get('variable')}"
    elif anim == "append":
        detail = f" {step.get('array')}.append({step.get('value')})"
    elif anim == "pop":
        detail = f" {step.get('array')}.pop()={step.get('value')}"
    elif anim == "dict_update":
        detail = f" {step.get('dict_var')}[{step.get('key')}] {step.get('action')}"
    code = (step.get("code") or "").strip()
    return f"[{index}] L{step.get('line')} {code} [{anim}{detail}] vars={_compact_vars(step.get('variables'))}"


def _compact_trace(steps: list) -> tuple:
    """Return (compact_lines, how_many_steps_were_included)."""
    lines = []
    total = 0
    for i, step in enumerate(steps):
        if i >= MAX_EXPLAIN_STEPS or total > MAX_PROMPT_CHARS:
            break
        line = _compact_step(i, step)
        lines.append(line)
        total += len(line) + 1
    return lines, len(lines)


# --------------------------------------------------------------------------- #
# Parsing + validation of the LLM's JSON array                                #
# --------------------------------------------------------------------------- #

def _extract_json_values(text: str) -> list:
    """Try several shapes the model may return: bare array, fenced array,
    array with prose around it, or an object wrapping the array."""
    cleaned = re.sub(r"```[a-zA-Z]*", "", text).replace("```", "").strip()
    cleaned = re.sub(r",\s*\]", "]", cleaned)

    candidates = []
    try:
        candidates.append(json.loads(cleaned))
    except Exception:
        pass

    start, end = cleaned.find("["), cleaned.rfind("]")
    if start != -1 and end > start:
        try:
            candidates.append(json.loads(cleaned[start:end + 1]))
        except Exception:
            pass

    for opener in ("[", "{"):
        idx = cleaned.find(opener)
        if idx == -1:
            continue
        try:
            value, _ = json.JSONDecoder().raw_decode(cleaned[idx:])
            candidates.append(value)
        except Exception:
            continue

    for value in candidates:
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            for nested in value.values():
                if isinstance(nested, list):
                    return nested
    return []


def _parse_explanations(reply: str, expected: int) -> list:
    data = _extract_json_values(reply)
    if not data:
        raise ValueError("Expected a JSON array, got something else.")
    result = []
    for item in data[:expected]:
        if isinstance(item, str) and item.strip():
            result.append(item.strip())
        elif isinstance(item, dict):
            # Accept {"explanation": "..."} style items too.
            text = item.get("explanation") or item.get("text") or ""
            result.append(str(text).strip())
        else:
            result.append("")
    return result


# --------------------------------------------------------------------------- #
# Public entry point                                                          #
# --------------------------------------------------------------------------- #

def explain_steps(trace: dict, code: str, problem: str, use_llm: bool = True) -> dict:
    """Attach a short `explanation` string to every step of the trace.

    Uses one LLM call (capped by MAX_EXPLAIN_STEPS / MAX_PROMPT_CHARS); any
    step not covered by the validated LLM output gets the templated fallback.
    With ``use_llm=False`` the templated fallbacks are used directly — the
    deterministic test seam runs this way so /session never touches a network.
    """
    steps = trace.get("steps", [])
    if not steps:
        return trace

    n = len(steps)
    fallbacks = fallback_explanations(steps)
    explanations = [""] * n

    compact_lines, included = _compact_trace(steps)
    covered = 0
    if use_llm and included:
        try:
            reply = ask_llm(
                _SYSTEM,
                _USER.format(
                    problem=problem,
                    code=code,
                    trace="\n".join(compact_lines),
                    count=included,
                ),
                temperature=0.1,
                timeout=8.0,
            )
            parsed = _parse_explanations(reply, included)
            for i in range(included):
                if i < len(parsed) and parsed[i]:
                    explanations[i] = parsed[i]
                    covered += 1
        except LLMUnavailableError:
            # The LLM is genuinely unreachable: fail the session honestly
            # rather than narrating real trace data with templated mock text.
            print("  Explanation generation aborted — LLM is off.", flush=True)
            raise
        except Exception as exc:
            print(f"  Explanation generation failed, using fallbacks: {exc}", flush=True)
        if covered == 0 and included:
            print("  LLM explanations were invalid/missing; using templated fallbacks.", flush=True)

    # Fill anything not covered (either failed, or beyond the cap).
    for i in range(n):
        if not explanations[i]:
            explanations[i] = fallbacks[i]

    for step, explanation in zip(steps, explanations):
        step["explanation"] = explanation

    return trace
