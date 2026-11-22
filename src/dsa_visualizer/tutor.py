"""CogniDSA Tutor Module.

Generates direct, reasoned, semantic AI tutor answers for user questions
asked in the State-Wise Help Chat, grounded in the problem, current execution step,
code lines, variable states, and algorithm mechanics.

Supports high-speed Groq-hosted models (e.g. Llama 3.3 70B / 3.1 8B) for ultra-low
latency step-wise responses.
"""

import sys as _sys
try:
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import json
import time
from typing import Any, Optional
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI

from dsa_visualizer.config import settings
from dsa_visualizer.llm import (
    ask_llm,
    invoke_with_deadline,
    build_llm_targets as build_canonical_targets,
    is_model_cooled,
    note_rate_limit,
    budget_wait,
    record_llm_usage,
)
from misconception_math import clamp_delta, severity_magnitude

TUTOR_SYSTEM_PROMPT = """You are CogniDSA's friendly and expert DSA Tutor.
A learner is stepping through a visual execution trace of a Python algorithm and asked a question about the current step.

YOUR ROLE:
- Answer the semantic intent of the user's specific question directly, concisely, and accurately (in 2 to 4 clear sentences).
- Address "why", "what", "how", "what if", or conceptual questions by explaining the algorithmic reasoning, design decisions, mathematical logic, or data structure mechanics.
- Do NOT just echo or repeat the raw code or variable dump. Explain the underlying purpose and reason why it matters to solving the problem.
- If the user asks about function parameters, variables, pointer movements, swaps, conditions, or invariants, explain their role in solving the problem clearly.
- Keep your tone encouraging, pedagogical, and beginner-friendly."""


TUTOR_CANDIDATE_MODELS = [
    # Verified live on OpenRouter's free tier (2026-11-11): the old
    # qwen3.8-27b:free / llama-3.x:free slugs now 404 as "unavailable for free".
    "nvidia/nemotron-3.5-lightning:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "cohere/north-mini-code:free",
    "liquid/lfm-2.5-2.6b:free",
]


def is_invalid_tutor_reply(text: str) -> bool:
    """Check if the LLM output is an invalid safety metadata string or classification artifact."""
    if not text or not text.strip():
        return True
    t_clean = text.strip()
    t_lower = t_clean.lower()
    if "user safety:" in t_lower or t_lower in ["safe", "unsafe", "none", "ok", "error"]:
        return True
    if (t_clean.startswith("REC-") or t_clean.startswith("SORT-") or t_clean.startswith("ARR-")) and len(t_clean) <= 12:
        return True
    if len(t_clean) < 12 and not any(w in t_lower for w in ["yes", "no", "true", "false"]):
        return True
    return False


def get_tutor_llm(
    temperature: float = 0.2,
    max_tokens: int = 512,
    model: Optional[str] = None,
    timeout: float = 12.0,
) -> BaseChatModel:
    """Return a specialized low-latency LLM client for Step-Wise Help Chat (Groq / Llama / OpenRouter)."""
    provider = settings.tutor_llm_provider.lower()
    chosen_model = model or settings.tutor_model or "llama-3.3-70b-versatile"
    reasoning_kw: dict = {}
    if chosen_model.startswith("openai/gpt-oss"):
        # Reasoning-capable: keep hidden chain-of-thought from eating the
        # 512-token tutor budget (passed explicitly to avoid the
        # model_kwargs deprecation warning).
        reasoning_kw = {"reasoning_effort": "low"}

    # 1. Direct Groq API integration (high speed Llama inference)
    if provider == "groq" and settings.is_groq_configured:
        return ChatOpenAI(
            model=chosen_model,
            api_key=settings.groq_api_key,
            base_url="https://api.groq.com/openai/v1",
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=1,
            request_timeout=timeout,
            **reasoning_kw,
        )

    # 2. OpenRouter provider using specific instruct chat models (never generic moderation models)
    target_model = model or (settings.llm_model if settings.llm_model != "openrouter/free" else "meta-llama/llama-3.3-70b-instruct:free")
    return ChatOpenAI(
        model=target_model,
        api_key=settings.openrouter_api_key,
        base_url="https://openrouter.ai/api/v1",
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=1,
        request_timeout=timeout,
        **reasoning_kw,
        default_headers={
            "HTTP-Referer": "http://localhost",
            "X-Title": "CogniDSA State-Wise Tutor",
        },
    )


def ask_tutor_llm(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
    max_tokens: int = 512,
    timeout: float = 12.0,
) -> str:
    """Execute tutor LLM call with candidate rotation and safety filtering.

    Walks the canonical (provider, model, options) chain so every candidate is
    queried at the RIGHT endpoint: a Groq model name goes to Groq and an
    OpenRouter ``:free`` slug to OpenRouter. Previously the endpoint was picked
    once from ``TUTOR_LLM_PROVIDER``, so OpenRouter model names were sent to
    Groq and each printed a "model not found" 404 in the terminal.

    Each Groq model has its own ~8k TPM bucket, so a rate-limited model is
    parked individually (its own cooldown) and rotation moves to the next
    candidate immediately.
    """
    from dsa_visualizer.llm import (
        build_llm_targets,
        get_llm,
        invoke_with_deadline,
        is_model_cooled,
        note_rate_limit,
    )

    last_error = None
    for provider, model_name, opts in build_llm_targets():
        try:
            if provider and is_model_cooled(provider, model_name):
                continue  # this model's own TPM bucket is empty — next candidate
            llm = get_llm(
                temperature=temperature,
                max_tokens=max_tokens,
                model=model_name,
                timeout=timeout,
                provider=provider or None,
                model_kwargs=opts or None,
            )
            response = invoke_with_deadline(
                llm,
                [("system", system_prompt), ("user", user_prompt)],
                deadline_s=timeout,
            )
            if response and response.content:
                reply = str(response.content).strip()
                # Ensure the response is an actual answer, not a safety/moderation string
                if not is_invalid_tutor_reply(reply):
                    return reply
                print(f"  Tutor model {model_name} returned safety/invalid output '{reply}'. Trying next candidate...", flush=True)
        except Exception as exc:
            last_error = exc
            print(f"  Tutor model {model_name} error: {exc}. Trying next candidate...", flush=True)
            if provider and note_rate_limit(provider, model_name, exc) is not None:
                continue  # rate-limited: park THIS model only, move on

    # Fallback to general ask_llm
    try:
        fallback_reply = ask_llm(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
        ).strip()
        if not is_invalid_tutor_reply(fallback_reply):
            return fallback_reply
    except Exception as exc:
        last_error = exc

    raise RuntimeError(f"Failed to obtain tutor LLM response: {last_error}")


def generate_fallback_pedagogical_answer(
    problem: str,
    user_prompt: str,
    code_line: Optional[str] = None,
    variables: Optional[dict[str, Any]] = None,
    explanation: Optional[str] = None,
) -> str:
    """Generate a high-quality contextual explanation if all external LLM endpoints are unreachable."""
    q_lower = user_prompt.lower()
    code_str = (code_line or "").strip()
    vars_str = json.dumps(variables or {})

    if "nums" in q_lower or "param" in q_lower or "argument" in q_lower:
        return f"In this algorithm ({problem}), the parameter `{code_str or 'nums'}` is passed as the input collection being processed. It allows the function to inspect, modify, or iterate over the elements in scope ({vars_str}) to produce the expected result."
    if "why" in q_lower or "how" in q_lower:
        return f"At this step, the code `{code_str}` executes to update the algorithm's active state. Current live variables in scope are {vars_str}. {explanation or 'This step advances the search pointers or updates the working state towards the termination condition.'}"
    return f"This step executes `{code_str}` with current variables {vars_str}. {explanation or 'It performs the necessary state transformation for this iteration of the algorithm.'}"


def generate_tutor_answer(
    problem: str,
    user_prompt: str,
    step_index: int,
    code_line: Optional[str] = None,
    variables: Optional[dict[str, Any]] = None,
    explanation: Optional[str] = None,
    full_code: Optional[str] = None,
    animation_type: Optional[str] = None,
    surrounding_steps: Optional[dict[str, Any]] = None,
) -> str:
    """Generate a reasoned, contextual tutor answer using the Groq/Llama tutor model."""
    vars_str = json.dumps(variables or {}, ensure_ascii=False)

    surrounding_info = ""
    if surrounding_steps:
        prev_s = surrounding_steps.get("prev")
        next_s = surrounding_steps.get("next")
        if prev_s:
            surrounding_info += f"\n- Previous Step ({prev_s.get('step', '?')}): `{prev_s.get('code', '').strip()}` with vars {json.dumps(prev_s.get('variables', {}))}"
        if next_s:
            surrounding_info += f"\n- Next Step ({next_s.get('step', '?')}): `{next_s.get('code', '').strip()}` with vars {json.dumps(next_s.get('variables', {}))}"

    user_message = f"""Problem: {problem}

Complete Algorithm Code:
```python
{full_code or (code_line or '')}
```

Current Trace State:
- Step Number: {step_index + 1}
- Executed Code Line: `{code_line or ''}`
- Variables in Scope: {vars_str}
- Animation / Action: {animation_type or 'line'}
- Step Trace Note: {explanation or ''}{surrounding_info}

Learner's Question:
"{user_prompt}"

Answer the learner's question clearly and accurately based on the problem and step context:"""

    try:
        reply = ask_tutor_llm(
            system_prompt=TUTOR_SYSTEM_PROMPT,
            user_prompt=user_message,
            temperature=0.2,
            max_tokens=512,
            timeout=12.0,
        )
        if not is_invalid_tutor_reply(reply):
            return reply.strip()
    except Exception as exc:
        print(f"  [tutor] Tutor LLM generation exception: {exc}. Generating pedagogical fallback...", flush=True)

    # Return guaranteed high-quality natural language answer
    return generate_fallback_pedagogical_answer(
        problem=problem,
        user_prompt=user_prompt,
        code_line=code_line,
        variables=variables,
        explanation=explanation,
    )


VALID_MISCONCEPTION_IDS = {
    "ARR-01", "ARR-02", "ARR-03", "ARR-04", "ARR-05",
    "REC-01", "REC-02", "REC-03", "REC-04", "REC-05",
    "SORT-01", "SORT-02", "SORT-03", "SORT-04", "SORT-05",
    "COMP-01", "NONE"
}

VALID_SEVERITIES = {"none", "very_low", "low", "medium", "high", "very_high"}

SEVERITY_WEIGHT_MAP = {
    "none": 0.0,
    "very_low": 0.2,
    "low": 0.4,
    "medium": 0.6,
    "high": 0.8,
    "very_high": 1.0,
}

STRUCTURED_CLASSIFIER_PROMPT = """You are an expert DSA Educational Pedagogy Diagnostic Classifier.
Your task is to analyze a learner's question about an algorithm execution step and determine if the question exhibits or stems from a conceptual misconception.

You MUST respond strictly with a valid JSON object matching this schema:
{
  "misconception_id": "<ID or NONE>",
  "severity": "<none | very_low | low | medium | high | very_high>",
  "misconception_delta": <integer from -35 to 35, never 0 when a misconception is present>,
  "rationale": "<one concise sentence explaining the diagnosis>"
}

CANONICAL MISCONCEPTION TAXONOMY:
- ARR-01: Pointer crossing without bounds verification (e.g. pointers pass each other, left > right without check).
- ARR-02: Index vs. value conflation (e.g. comparing left index directly with target instead of arr[left]).
- ARR-03: Off-by-one boundary (e.g. inclusive vs. exclusive index, nums[len(nums)], <= instead of <).
- ARR-04: Uncoordinated dual pointer movement or unintended pointer reset (e.g. slow pointer resets to 0 every time).
- ARR-05: Subarray slice reference mutation assumption (assuming slicing creates an in-place mutable reference).
- REC-01: Missing, unreachable, or infinite recursion base case (recursion runs forever without terminating).
- REC-02: Improper return value propagation in recursive calls (forgetting return on recursive step).
- REC-03: Assuming stack frames share local state across recursive levels.
- REC-04: Assuming recursive branches execute concurrently/in parallel.
- SORT-01: Off-by-one in partition boundary (Hoare/Lomuto) - inclusive vs exclusive pointer bounds causing overlap or failing to step past the pivot.
- SORT-02: Overwrite vs swap - direct assignment destroying an element instead of swapping/shifting (duplicate values, lost elements).
- SORT-03: Redundant inner/outer loop boundary traversal - re-scanning already-sorted regions, failing to shrink inner loop bounds.
- SORT-04: Out-of-place vs in-place merge instability - merging sorted segments in place without a buffer, wrong offsets, dropped tail.
- SORT-05: Pivot element overwrite during partition - referencing arr[pivot_idx] after the pivot moved, stale/moved pivot.
- COMP-01: Asymptotic complexity overestimation (e.g. assuming single loop or binary search is O(N^2)).
- NONE: The question is conceptually sound, asking for standard explanation, syntax clarification, or has no conceptual error.

SEVERITY GUIDELINES:
- "none": No misconception detected (misconception_id must be "NONE").
- "very_low": Minor stylistic curiosity or slightly suboptimal intuition that does not break logic.
- "low": Mild confusion on non-critical step details.
- "medium": Moderate conceptual confusion affecting edge-case understanding.
- "high": Serious logical flaw that causes incorrect algorithmic results (e.g. off-by-one index error).
- "very_high": Critical failure causing infinite loop, crash, recursion depth error, or memory corruption.

MISCONCEPTION_DELTA GUIDELINES:
- The delta is how much the misconception's strength percentage should move.
- Positive delta (1..35) = the question strengthens/reveals the misconception.
- Negative delta (-35..-1) = the question shows understanding and weakens it.
- Scale the magnitude with severity: very_low ~7, low ~14, medium ~21, high ~28, very_high ~35.
- Never output 0 when a misconception is present. The app clamps and validates it anyway.
- When "misconception_id" is "NONE", set "misconception_delta": 0.

RULES:
1. Output ONLY the JSON object. No preamble, no backticks, no markdown code fence.
2. A question that merely asks for an explanation is NONE. But a question that asserts or presupposes an incorrect belief about the algorithm (e.g. "X happens, right?", "can I do Y?") is NOT NONE - classify the underlying misconception.
3. If the question is valid or general inquiry, set "misconception_id": "NONE", "severity": "none", and "misconception_delta": 0.
"""

CLASSIFIER_SYSTEM_PROMPT = STRUCTURED_CLASSIFIER_PROMPT


def get_structured_classifier_llm(
    temperature: float = 0.0,
    max_tokens: int = 160,
    model: Optional[str] = None,
    provider_override: Optional[str] = None,
    timeout: float = 8.0,
    model_kwargs: Optional[dict] = None,
) -> BaseChatModel:
    """Return an LLM client configured with JSON response format for structured classification."""
    provider = provider_override or settings.tutor_llm_provider.lower()
    chosen_model = model or settings.classifier_model
    merged_kwargs = dict(model_kwargs or {})
    merged_kwargs.setdefault("response_format", {"type": "json_object"})
    if provider == "groq" and settings.is_groq_configured and str(chosen_model).startswith("openai/gpt-oss"):
        merged_kwargs.setdefault("reasoning_effort", "low")
    # reasoning_effort is a first-class ChatOpenAI parameter — extract it so it
    # is not duplicated inside model_kwargs (which raises a UserWarning).
    reasoning_effort = merged_kwargs.pop("reasoning_effort", None)
    reasoning_kw = {"reasoning_effort": reasoning_effort} if reasoning_effort else {}

    if provider == "groq" and settings.is_groq_configured:
        return ChatOpenAI(
            model=chosen_model,
            api_key=settings.groq_api_key,
            base_url="https://api.groq.com/openai/v1",
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=0,
            timeout=timeout,
            request_timeout=timeout,
            model_kwargs=merged_kwargs,
            **reasoning_kw,
        )

    target_model = model or settings.fallback_model or "nvidia/nemotron-3.5-lightning:free"
    return ChatOpenAI(
        model=target_model,
        api_key=settings.openrouter_api_key,
        base_url="https://openrouter.ai/api/v1",
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=0,
        timeout=timeout,
        request_timeout=timeout,
        model_kwargs=merged_kwargs,
        **reasoning_kw,
        default_headers={
            "HTTP-Referer": "http://localhost",
            "X-Title": "CogniDSA Structured Classifier",
        },
    )


def clean_misconception_label(raw_text: str) -> Optional[str]:
    """Clean and validate an extracted misconception label from LLM output."""
    if not raw_text:
        return None
    import re
    cleaned = raw_text.strip().strip('"\'`').strip()
    cleaned = re.sub(r'^(?:misconception(?:\s*id)?|label|result)\s*:\s*', '', cleaned, flags=re.IGNORECASE).strip()
    cleaned = cleaned.strip('"\'`').strip()

    if not cleaned or cleaned.upper() == "NONE" or cleaned.lower() in [
        "none", "no misconception", "n/a", "null", "no", "clean"
    ]:
        return None

    # Check for canonical taxonomy codes first
    match = re.search(r'\b(REC-\d{2}|SORT-\d{2}|ARR-\d{2}|COMP-\d{2})\b', cleaned.upper())
    if match:
        return match.group(1)

    # Accept concise, high-signal descriptive labels (between 3 and 60 chars)
    if 3 <= len(cleaned) <= 60 and '\n' not in cleaned and not cleaned.endswith('.'):
        return cleaned

    return None


OFFLINE_SEVERITY_MAP = {
    "REC-01": ("very_high", 1.0),
    "REC-02": ("high", 0.8),
    "REC-03": ("medium", 0.6),
    "REC-04": ("medium", 0.6),
    "REC-05": ("high", 0.8),
    "ARR-01": ("high", 0.8),
    "ARR-02": ("medium", 0.6),
    "ARR-03": ("high", 0.8),
    "ARR-04": ("medium", 0.6),
    "ARR-05": ("medium", 0.6),
    "SORT-01": ("high", 0.8),
    "SORT-02": ("high", 0.8),
    "SORT-03": ("low", 0.4),
    "SORT-04": ("medium", 0.6),
    "SORT-05": ("high", 0.8),
    "COMP-01": ("low", 0.4),
}


def classify_misconception_structured(
    problem: str,
    user_prompt: str,
    code_line: Optional[str] = None,
    concept: Optional[str] = None,
    variables: Optional[dict[str, Any]] = None,
    full_code: Optional[str] = None,
) -> dict[str, Any]:
    """Dedicated context-aware structured misconception classification node using Groq with OpenRouter fallback."""
    import re
    user_msg = f"""Problem: {problem}
Target Concept: {concept or 'general DSA'}
Full Code:
```python
{full_code or (code_line or '')}
```
Executed Line: `{code_line or ''}`
Current Variables: {json.dumps(variables or {}, ensure_ascii=False)}

Learner's Question:
"{user_prompt}"

Classify into the required JSON object:"""

    # Build sequence of execution targets from the canonical chain:
    # (provider, model_name, model_options)
    targets = build_llm_targets()

    for provider, model_name, model_opts in targets:
        try:
            if is_model_cooled(provider, model_name):
                continue  # this model's own TPM bucket is empty — next model
            llm = get_structured_classifier_llm(
                model=model_name,
                provider_override=provider,
                timeout=6.0,
                model_kwargs=model_opts,
            )
            res = invoke_with_deadline(
                llm,
                [("system", STRUCTURED_CLASSIFIER_PROMPT), ("user", user_msg)],
                deadline_s=6.0,
            )
            if res and res.content:
                text = str(res.content).strip()
                data = json.loads(text)
                misc_id = str(data.get("misconception_id", "")).strip().upper()
                sev = str(data.get("severity", "medium")).strip().lower()
                rationale = str(data.get("rationale", "")).strip()

                if misc_id not in VALID_MISCONCEPTION_IDS:
                    matched_code = re.search(r'\b(ARR-\d{2}|REC-\d{2}|SORT-\d{2}|COMP-\d{2})\b', misc_id)
                    misc_id = matched_code.group(1) if matched_code else "NONE"

                if sev not in VALID_SEVERITIES:
                    sev = "medium" if misc_id != "NONE" else "none"

                # Severity calibration: the offline taxonomy map is the floor.
                # If the LLM under-rates a known misconception, lift it.
                if misc_id != "NONE" and misc_id in OFFLINE_SEVERITY_MAP:
                    off_sev, _off_w = OFFLINE_SEVERITY_MAP[misc_id]
                    if SEVERITY_WEIGHT_MAP.get(off_sev, 0.0) > SEVERITY_WEIGHT_MAP.get(sev, 0.0):
                        sev = off_sev

                # Double check against local regex fallback if NONE was returned
                if misc_id == "NONE":
                    local_match = match_taxonomy_signatures(user_prompt)
                    if local_match:
                        misc_id = local_match
                        sev, _ = OFFLINE_SEVERITY_MAP.get(local_match, ("high", 0.8))
                        rationale = f"Matched local CS taxonomy signature for {local_match}"

                if misc_id == "NONE":
                    delta = 0
                else:
                    delta = clamp_delta(
                        data.get("misconception_delta", 0),
                        severity=sev,
                        severity_weight=SEVERITY_WEIGHT_MAP.get(sev, 0.0),
                    )

                return {
                    "misconception_id": None if misc_id == "NONE" else misc_id,
                    "severity": sev if misc_id != "NONE" else "none",
                    "severity_weight": SEVERITY_WEIGHT_MAP.get(sev, 0.0) if misc_id != "NONE" else 0.0,
                    "misconception_delta": delta,
                    "rationale": rationale,
                    "model_used": f"{provider}:{model_name}"
                }
        except Exception as exc:
            # Continue to next candidate model or fallback
            note_rate_limit(provider, model_name, exc)  # parks the model on 429
            pass

    # Offline / signature fallback
    local_sig = match_taxonomy_signatures(user_prompt)
    if local_sig:
        sev, weight = OFFLINE_SEVERITY_MAP.get(local_sig, ("high", 0.8))
        return {
            "misconception_id": local_sig,
            "severity": sev,
            "severity_weight": weight,
            "misconception_delta": severity_magnitude(sev, weight),
            "rationale": f"Offline signature match for {local_sig}",
            "model_used": "offline_signature_matcher"
        }

    return {
        "misconception_id": None,
        "severity": "none",
        "severity_weight": 0.0,
        "misconception_delta": 0,
        "rationale": "No misconception detected (fallback)",
        "model_used": "offline_default"
    }


# ----------------------------------------------------------------------------
# Test-phase suite generation (sibling problem + verified cases)
# ----------------------------------------------------------------------------

TEST_SUITE_GENERATION_PROMPT = """You are CogniDSA's test-phase designer.
Given the problem a learner just visualized and practiced, build a small CODING TEST:
a sibling problem with the SAME algorithmic structure/concept but DIFFERENT concrete data.

You MUST respond strictly with a valid JSON object matching this schema:
{
  "title": "<short title, max 60 chars>",
  "problem": "<the sibling problem statement, referencing the provided original but with new data/constraints>",
  "entry_function": "<exact function name the learner must implement>",
  "starter_code": "<a Python snippet with ONLY the function signature + comments; pass body>",
  "reference_code": "<a correct, import-free Python implementation of entry_function>",
  "cases": [
    {"name": "Case 1 (visible)", "input": <list of positional arguments>, "expected": <return value>, "hidden": false, "explanation": "<one or two sentences explaining WHY this example produces that output, mentioning the algorithm's key step>"},
    {"name": "Case 2 (visible)", "input": ..., "expected": ..., "hidden": false, "explanation": "..."},
    {"name": "Case 3 (hidden)", "input": ..., "expected": ..., "hidden": true},
    {"name": "Case 4 (hidden)", "input": ..., "expected": ..., "hidden": true},
    {"name": "Case 5 (hidden)", "input": ..., "expected": ..., "hidden": true}
  ]
}

RULES:
1. Exactly 5 cases, the first 2 "hidden": false, the last 3 "hidden": true.
2. "input" is a JSON array of POSITIONAL arguments for entry_function (strings, ints, floats, or nested lists).
3. At least one hidden case should be an edge case (empty input, single element, or a boundary value).
4. The two VISIBLE cases MUST carry an "explanation" (like LeetCode examples: Input / Output / Explanation) — a concise learner-friendly walkthrough of why the expected output follows.
5. reference_code must NEVER import anything and must terminate on every case.
5. It must be solvable in Python using only builtins (no restricted modules).
6. Output ONLY the JSON object. No preamble, no markdown fence.
"""


def build_llm_targets() -> "list[tuple[str, str, dict]]":
    """(provider, model, options) candidates for test-phase calls.

    Delegates to the canonical chain in ``llm.py`` (Groq: gpt-oss-120b →
    gpt-oss-20b → qwen3.8-27b, each with its own ~8k TPM bucket; then the
    OpenRouter fallbacks). Kept here so tests can monkeypatch this name.
    """
    return build_canonical_targets()


TEST_ANALYSIS_PROMPT = """You are an expert DSA Educational Pedagogy Diagnostic Classifier for CODING TEST submissions.
Analyze the learner's submitted solution to a test problem and decide how it should move one tracked misconception's strength.

You MUST respond strictly with a valid JSON object matching this schema:
{
  "misconception_id": "<ID or NONE>",
  "severity": "<none | very_low | low | medium | high | very_high>",
  "rationale": "<one concise sentence explaining the diagnosis>"
}

CANONICAL MISCONCEPTION TAXONOMY (definitions and signatures are authoritative):
- ARR-01: Pointer crossing without bounds check — inner pointer loops (e.g. `while s[i] != s[j]: i += 1`) lack the `left < right` guard, so pointers run off the array/string (IndexError) or read crossed elements.
- ARR-02: Index vs. value conflation — comparing an element to a bare index (`s[i] != j`), keying a dict by index (`seen[i] = v`) instead of by value, or returning values where indices were requested.
- ARR-03: Off-by-one boundary — exclusive bound used as inclusive (`right = len(nums)`), window size computed as `right - left` instead of `right - left + 1`, or stopping one element/step early.
- ARR-04: Uncoordinated dual pointer movement — both pointers advanced in lock-step, or one jumps extra, regardless of the comparison outcome, skipping valid segments.
- ARR-05: Slice aliasing illusion — mutating a slice copy (`nums[:k]`, `arr[left:right]`) expecting the original list to change; slices are copies, not live views.
- REC-01: Missing or unreachable base case — recursion with no base-case check, the base check placed AFTER the recursive call, or the base covering only a narrower boundary than the guaranteed call (RecursionError or never-terminating chain).
- REC-02: Missing return-value propagation — a recursive result is computed but not returned, or a recursive helper is called without `return`, so intermediate frames yield None.
- REC-03: Shared-state pollution across frames — a shared list/path/accumulator is mutated before a recursive call without being undone afterwards (missing pop/backtrack), so later branches see polluted state.
- REC-04: Parallel-branch illusion — multiple recursive branches treated as one stream: branch results combined with `or` or `max` instead of summing, a second assignment overwriting the first branch's result, only one branch recursed into, or branch order/role ignored.
- REC-05: Accumulator dropped — an accumulated result passed down the recursive chain but lost: the base case returns a literal (0/1) instead of `acc`, `acc` is not carried into the recursive call, the recursive call's value is discarded while a stale local is returned, or a wrapper discards the helper's accumulated result.
- SORT-01: Quicksort partition boundary error — inclusive/exclusive pointer confusion in a partition scheme: pointers not stepped past each other or past the pivot, recursion boundaries that re-visit the pivot slot (`qs(lo, p)`, `qs(p, hi)`) or skip a slot (`i - 2`, `i + 2`), or the pivot never placed back / placed via the wrong slot. Symptom: infinite recursion, or recursion terminating but leaving the array unsorted.
- SORT-02: Overwrite instead of swap — an element is relocated by direct assignment (`arr[j] = arr[j + 1]`, `arr[i] = arr[m]`, shifting without holding the key) destroying the displaced value; outputs contain duplicated values and lost elements.
- SORT-03: Loop boundary / scan-window error — an inner loop re-traverses sorted regions, never shrinks, shrinks from the wrong end, its window still includes the sorted prefix, or its bounds are inverted so the loop never runs.
- SORT-04: In-place merge corruption — merging two sorted segments in place via naive exchanges without a buffer, copying the merged result back at wrong offsets, or dropping one half's remaining tail.
- SORT-05: Pivot slot referenced after it moves — the pivot is tracked by slot index (`arr[pivot_idx]`) while partition swaps silently move that value elsewhere, so later comparisons dereference a stale/moved pivot (the wandering "pivot chase").
- COMP-01: Asymptotic complexity overestimation.
- NONE: No misconception is indicated.

CONTRASTIVE PAIRS (commonly confused — use these to disambiguate):
- A shift/assignment that loses a value = SORT-02. A swap or boundary error inside partition recursion = SORT-01. A loop scanning the wrong range = SORT-03.
- A base case returning a literal instead of `acc`, or `acc` not forwarded, or a discarded recursive value in accumulator code = REC-05. A computed result simply not returned = REC-02. Branch sub-results merged wrongly (or / overwrite / single branch) = REC-04.
- A pivot tracked by an index that a swap invalidates = SORT-05. Reserve ARR-03 for off-by-one bounds in plain two-pointer/array scans — not quicksort partition recursion.

HOW TO JUDGE:
- If SOME tests failed: the submission STRENGTHENS exactly one misconception, and you MUST name a taxonomy id — "NONE" is NOT allowed for a failing submission. Pick the single taxonomy id whose definition best matches the flawed logic, and mentally trace the failing input before choosing. If no signature fits perfectly, choose the CLOSEST class by behavior (a subtle bug still embodies some misconception). Severity: very_high for infinite loop/recursion depth, high for wrong results, medium for edge cases, low for cosmetic issues.
- If ALL tests passed: answer NONE unless the code contains a CONCRETE signature listed above that you can point to in the code. Correct standard implementations are always NONE: a correct Lomuto or Hoare quicksort, a correct merge sort, insertion sort that holds the key, a correct two-pointer scan with bounds checks, and correct accumulator recursion (base `return acc`, recursive `return f(n - 1, acc + x)`). Do not flag code merely for looking complex or unusual.
- The scoring engine forces the delta's SIGN automatically: failures increase (positive), all-pass decreases (negative). Severity only chooses the MAGNITUDE (very_low ~7 ... very_high ~35).

RULES:
1. Output ONLY the JSON object. No preamble, no markdown fence.
2. Never output a delta yourself; severity alone is enough.
"""

def generate_test_suite(
    concept: Optional[str],
    original_problem: str,
) -> dict[str, Any]:
    """Generate a sibling-problem test suite; fall back to the offline template.

    The reference code is executed against every generated case so the recorded
    expectations can never contradict the authoritative reference. If the LLM
    is unreachable or the suite is inconsistent, a hand-verified concept
    template is used instead.
    """
    from test_engine import fallback_suite, normalize_suite, run_test_case

    user_msg = f"""Target Concept: {concept or 'general DSA'}
Original problem the learner just visualized:
"{original_problem}"

Produce the test-suite JSON object now:"""

    targets = build_llm_targets()
    # Latency budget: 7 targets x 18s = 126s worst case made test generation
    # feel broken in the UI. Tight deadlines per provider tier plus a hard
    # global budget keep /test/start responsive; the hand-verified template
    # suite is the honest offline fallback.
    started = time.monotonic()
    GLOBAL_BUDGET_S = 75.0
    DEADLINES = {"groq": 15.0, "openrouter": 12.0}
    for provider, model_name, model_opts in targets:
        elapsed = time.monotonic() - started
        if elapsed >= GLOBAL_BUDGET_S:
            print(f"  [test-gen] Global budget exhausted after {elapsed:.0f}s — using template suite.", flush=True)
            break
        deadline = min(DEADLINES.get(provider, 12.0), max(6.0, GLOBAL_BUDGET_S - elapsed))
        try:
            if is_model_cooled(provider, model_name):
                continue  # this model's own TPM bucket is empty — next model
            llm = get_structured_classifier_llm(
                model=model_name,
                provider_override=provider,
                timeout=deadline,
                max_tokens=1100,
                model_kwargs=model_opts,
            )
            res = invoke_with_deadline(
                llm,
                [("system", TEST_SUITE_GENERATION_PROMPT), ("user", user_msg)],
                deadline_s=deadline,
            )
            text = str(res.content).strip() if res and res.content else ""
            text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            data = json.loads(text)
            if not isinstance(data, dict) or not isinstance(data.get("cases"), list) or not data.get("entry_function"):
                continue

            suite = normalize_suite(data)
            suite["entry_function"] = str(suite["entry_function"]).strip()
            # Trust the reference: validate + re-anchor expectations to its outputs.
            if not validate_reference_with_executor(suite):
                continue
            suite["model_used"] = f"{provider}:{model_name}"
            suite["offline"] = False
            return suite
        except Exception as exc:
            if note_rate_limit(provider, model_name, exc) is not None:
                # This model's own 8k TPM bucket is empty; fail over NOW.
                pass
            continue

    # Offline / static template fallback.
    fallback = fallback_suite(concept)
    validate_reference_with_executor(fallback)
    return fallback


def _validate_reference(suite: dict[str, Any]) -> bool:
    """Lazy indirection so tutor.py does not import the engine at module load."""
    from test_engine import validate_reference
    return validate_reference(suite)


def validate_reference_with_executor(suite: dict[str, Any]) -> bool:
    return _validate_reference(suite)


def analyze_test_submission(
    problem: str,
    concept: Optional[str],
    code: str,
    summary: dict[str, Any],
) -> dict[str, Any]:
    """Classify a submitted test solution into a misconception-delta direction.

    ``summary`` comes from the runner: ``{all_passed, failed_results,
    passed_count, failed_count, error_summary}``. Returns
    ``{misconception_id (or None), severity, direction (+1 fail / -1 pass),
    rationale, model_used}``. The final delta is derived server-side after the
    learner's current scores are known, so the offline path can target the
    strongest active misconception.
    """
    import re as _re

    failed_lines = ""
    for fr in summary.get("failed_results", [])[:3]:
        name = fr.get("name") or f"Case {fr.get('index', 0) + 1}"
        inj = fr.get("input") if fr.get("visible") else "(hidden input)"
        failed_lines += f"- {name}: input={inj}; expected={fr.get('expected') if (fr.get('visible') or fr.get('expected') is None) else '(hidden)'}"
        if fr.get("error"):
            failed_lines += f'; error: {str(fr["error"])[:200]}'
        elif fr.get("actual") is not None and fr.get("visible"):
            failed_lines += f"; produced: {str(fr.get('actual'))[:120]}"
        failed_lines += "\n"

    passed_note = f"{summary.get('passed_count', 0)} passed, {summary.get('failed_count', 0)} failed"
    outcome = "ALL TESTS PASSED" if summary.get("all_passed") else "SOME TESTS FAILED"

    user_msg = f"""Target Concept: {concept or 'general DSA'}
Test Problem:
"{problem}"

Test outcome: {outcome} ({passed_note})
{("Failed cases:" + chr(10) + failed_lines) if failed_lines else "No failed cases."}

Learner's submitted solution:
```python
{code[:4000]}
```

Classify the submission into the required JSON object:"""

    targets = build_llm_targets()
    for provider, model_name, model_opts in targets:
        try:
            if is_model_cooled(provider, model_name):
                continue  # this model's own TPM bucket is empty — next model
            if not budget_wait(provider, model_name):
                continue  # proactively budget-blocked (TPM window / TPD) — next model
            llm = get_structured_classifier_llm(
                model=model_name,
                provider_override=provider,
                timeout=8.0,
                max_tokens=200,
                model_kwargs=model_opts,
            )
            res = invoke_with_deadline(
                llm,
                [("system", TEST_ANALYSIS_PROMPT), ("user", user_msg)],
                deadline_s=8.0,
            )
            um = getattr(res, "usage_metadata", None)
            if um and um.get("total_tokens"):
                record_llm_usage(provider, model_name, int(um["total_tokens"]))
            text = str(res.content).strip() if res and res.content else ""
            data = json.loads(text)
            misc_id = str(data.get("misconception_id", "")).strip().upper()
            sev = str(data.get("severity", "medium")).strip().lower()

            match = _re.search(r'\b(ARR-\d{2}|REC-\d{2}|SORT-\d{2}|COMP-\d{2})\b', misc_id)
            misc_id = match.group(1) if match else ("NONE" if misc_id.upper() in ("", "NONE") else "NONE")

            if misc_id == "NONE" and not summary.get("all_passed"):
                local_match = match_taxonomy_signatures(code + " " + (summary.get("error_summary") or ""))
                if local_match:
                    misc_id = local_match

            if sev not in VALID_SEVERITIES:
                sev = "medium" if misc_id != "NONE" else ("low" if summary.get("all_passed") else "none")

            direction = -1 if summary.get("all_passed") else 1
            return {
                "misconception_id": None if misc_id == "NONE" else misc_id,
                "severity": sev if misc_id != "NONE" else "none",
                "direction": direction,
                "rationale": str(data.get("rationale", "")).strip(),
                "model_used": f"{provider}:{model_name}",
                "offline": False,
            }
        except Exception as exc:
            # Continue to next candidate model or fallback
            note_rate_limit(provider, model_name, exc)  # parks the model on 429
            continue

    # ---- Offline heuristic fallback ----
    local_sig = match_taxonomy_signatures(code + " " + (summary.get("error_summary") or ""))
    if summary.get("all_passed"):
        return {
            "misconception_id": local_sig,
            "severity": "low",
            "direction": -1,
            "rationale": "All tests passed (offline fallback): reducing the strongest tracked misconception.",
            "model_used": "offline_submission_analyzer",
            "offline": True,
        }
    if local_sig:
        sev, _weight = OFFLINE_SEVERITY_MAP.get(local_sig, ("high", 0.8))
        return {
            "misconception_id": local_sig,
            "severity": sev,
            "direction": 1,
            "rationale": f"Offline signature match for {local_sig} in the failing submission.",
            "model_used": "offline_submission_analyzer",
            "offline": True,
        }
    return {
        "misconception_id": None,
        "severity": "medium",
        "direction": 1,
        "rationale": "Some tests failed (offline fallback): increasing the strongest tracked misconception.",
        "model_used": "offline_submission_analyzer",
        "offline": True,
    }


QUIZ_SYSTEM_PROMPT = """You are CogniDSA's Theory Quiz Builder for DSA learners.
You build a single adaptive theory quiz aimed at ONE concept the learner just studied through
a visualization walkthrough and a coding test. The goal is to probe whether they truly
understand the concept theoretically — especially in areas where their tracked misconceptions live.

You MUST respond strictly with a valid JSON object matching EXACTLY this schema:
{
  "questions": [
    {
      "q_type": "mcq",
      "text": "<single multiple-choice question, one clear sentence-plus, no answer hinted in the stem>",
      "target_misconception": "<ID or NONE>",
      "options": ["<four option strings>", "<four option strings>", "<four option strings>", "<four option strings>"],
      "correct_index": <0..3>,
      "why": "<1-2 sentences shown AFTER grading, explaining the correct answer>"
    },
    {
      "q_type": "msq",
      "text": "<a select-all-that-apply question; state clearly how many statements are correct>",
      "target_misconception": "<ID or NONE>",
      "options": ["<option>", "<option>", "<option>", "<option>"],  // 4 to 6 options
      "correct_index": [<indices>, ...],  // ALL correct indices; at least one
      "why": "<1-2 sentences shown after grading>"
    },
    {
      "q_type": "interview",
      "text": "<open-ended explain-style question referencing what the learner's code did>",
      "target_misconception": "<ID or NONE>",
      "key_points": ["<point a learner MUST mention>", "<point>", "<point>"]  // 2 to 5 points
    }
  ]
}

HARD RULES:
1. Produce EXACTLY three questions, one of each type, in the order mcq, msq, interview.
2. Every option string must be UNIQUE and must NOT reveal or repeat the correct answer verbatim.
3. For MCQ: exactly one correct_index. For MSQ: 1 to (len(options) - 1) correct indices.
4. Allow no trick questions: each wrong option must be a plausible, well-phrased statement, and
   where a tracked misconception is targeted, at least one wrong option must embody that
   misconception exactly.
5. target_misconception must be one of the listed misconception IDs, or "NONE".
6. Output ONLY the JSON object. No preamble, no markdown fence, no commentary.
"""

QUIZ_INTERVIEW_JUDGE_PROMPT = """You are CogniDSA's Interview Answer Judge for DSA theory answers.
Grade the learner's free-text answer to an interview question against its required key points.

You MUST respond strictly with a valid JSON object matching this schema:
{
  "misconception_id": "<ID or NONE>",
  "severity": "<none | very_low | low | medium | high | very_high>",
  "misconception_delta": <integer from -35 to 35, never 0 when a misconception is present>,
  "rationale": "<1-2 sentences: verdict on the answer and what it missed or nailed>"
}

CANONICAL MISCONCEPTION TAXONOMY:
- ARR-01: Pointer crossing without bounds verification.
- ARR-02: Index vs. value conflation.
- ARR-03: Off-by-one boundary.
- ARR-04: Uncoordinated dual pointer movement or unintended pointer reset.
- ARR-05: Subarray slice reference mutation assumption.
- REC-01: Missing, unreachable, or infinite recursion base case.
- REC-02: Improper return value propagation in recursive calls.
- REC-03: Assuming stack frames share local state across recursive levels.
- REC-04: Assuming recursive branches execute concurrently/in parallel.
- SORT-01: Off-by-one in partition boundary (Hoare/Lomuto).
- SORT-02: Overwrite vs swap.
- SORT-03: Redundant inner/outer loop boundary traversal.
- SORT-04: Out-of-place vs in-place merge instability.
- SORT-05: Pivot element overwrite during partition.
- COMP-01: Asymptotic complexity overestimation.
- NONE: The answer is sound and shows understanding.

GRADING GUIDELINES:
- Strong understanding (requires NO key points missed) => ALWAYS a negative delta
  (understanding), even when misconception_id is NONE; the app will apply it to the
  learner's strongest tracked misconception. Scale by quality:
  all key points covered ~ -28, partial but clearly understanding ~ -14.
- Confusion or wrong ideas revealed => positive delta AND a misconception_id;
  scale severity: very_low ~7, low ~14, medium ~21, high ~28, very_high ~35.
- If the learner merely restates the question or answers vaguely, treat as very_low/low
  with a positive delta.
- Judge the CONTENT, not grammar or spelling.
- Output ONLY the JSON object. No preamble, no markdown fence.
"""


def generate_theory_quiz(
    concept: Optional[str],
    problem: str,
    learner_code: Optional[str],
    test_summary: Optional[str],
    tracked_misconceptions: list[dict[str, Any]],
    concept_summary: Optional[str] = None,
    target_misconception_id: Optional[str] = None,
) -> dict[str, Any]:
    """Generate a 3-question theory quiz (mcq + msq + interview) via the LLM.

    Mirrors :func:`analyze_test_submission`: iterates the Groq-first /
    OpenRouter-second target chain and returns a parsed quiz dict. Raises the
    last provider's exception so the caller can decide between retry and the
    honest "LLM is off" failure.
    """
    misco_lines = []
    for m in tracked_misconceptions[:5]:
        misco_lines.append(
            f"- {m.get('id')}: strength {m.get('strength')}% "
            f"(severity band '{m.get('severity')}')"
        )
    if not misco_lines:
        misco_lines.append(
            "- (none tracked yet — probe the concept's fundamental theory) "
            'use "NONE" as target_misconception for all questions'
        )

    user_msg = f"""Target Concept: {concept or 'general DSA'}
Problem the learner visualized (step-by-step execution):
"{problem}"

Theory summary of what was taught:
{concept_summary or '(the visualization walkthrough of the algorithm above)'}

The learner's submitted code from the coding test:
```python
{(learner_code or '').strip()[:4000] or '(no code captured — base everything on the visualization)'}
```

Coding-test outcome: {test_summary or 'unknown'}

Target misconception detected by the coding test (focus quiz questions here):
{ (target_misconception_id or 'NONE — probe the concept fundamentals') }

Currently tracked misconceptions for this learner:
{chr(10).join(misco_lines)}

Build the theory quiz now as one JSON object."""

    last_error: Optional[Exception] = None
    for provider, model_name, model_opts in build_llm_targets():
        for attempt in range(1, 3):  # 2 tries per provider
            try:
                if is_model_cooled(provider, model_name):
                    break  # this model's own TPM bucket is empty — next model
                llm = get_structured_classifier_llm(
                    temperature=0.3,
                    max_tokens=7000,
                    model=model_name,
                    provider_override=provider,
                    timeout=30.0 if attempt == 1 else 60.0,
                    model_kwargs=model_opts,
                )
                deadline = 30.0 if attempt == 1 else 60.0
                res = invoke_with_deadline(
                    llm,
                    [("system", QUIZ_SYSTEM_PROMPT), ("user", user_msg)],
                    deadline_s=deadline,
                )
                text = str(res.content).strip() if res and res.content else ""
                # tolerate a markdown fence sneaking in
                if text.startswith("```"):
                    text = text.strip("`")
                    if text.startswith("json"):
                        text = text[4:]
                    text = text.strip()
                data = json.loads(text)
                data["_model_used"] = f"{provider}:{model_name}"
                return data
            except Exception as exc:  # noqa: BLE001 — try next provider attempt
                last_error = exc
                print(
                    f"  [quiz] Quiz generation failed ({provider}:{model_name} "
                    f"attempt {attempt}/2): {exc}",
                    flush=True,
                )
                if note_rate_limit(provider, model_name, exc) is not None:
                    # This model's own 8k TPM bucket is empty; fail over NOW.
                    break
    raise RuntimeError(
        f"Theory quiz generation failed after trying all providers: {last_error}"
    )


def judge_interview_answer(
    concept: Optional[str],
    problem: str,
    question: str,
    key_points: list[str],
    learner_answer: str,
) -> dict[str, Any]:
    """Grade an interview (open-text) answer with the LLM judge.

    Returns ``{misconception_id, severity, severity_weight, delta, rationale,
    model_used, offline}``. Falls back to a deterministic key-point matcher
    when every provider is unreachable (marked ``offline: True``) so a submit
    can still complete without inventing a verdict — it uses only the quiz's
    own key points, no canned content.
    """
    bullets = chr(10).join(f"- {kp}" for kp in key_points)
    user_msg = f"""Target Concept: {concept or 'general DSA'}
Problem the learner studied:
"{problem}"

Interview question:
"{question}"

Required key points (a complete answer must cover these):
{bullets}

Learner's answer:
\"\"\"{(learner_answer or '').strip()[:3000]}\"\"\"

Grade the answer now as one JSON object."""

    last_error: Optional[Exception] = None
    for provider, model_name, model_opts in build_llm_targets():
        for attempt in range(1, 3):
            try:
                if is_model_cooled(provider, model_name):
                    break  # this model's own TPM bucket is empty — next model
                llm = get_structured_classifier_llm(
                    temperature=0.0,
                    max_tokens=300,
                    model=model_name,
                    provider_override=provider,
                    timeout=30.0 if attempt == 1 else 60.0,
                    model_kwargs=model_opts,
                )
                deadline = 30.0 if attempt == 1 else 60.0
                res = invoke_with_deadline(
                    llm,
                    [("system", QUIZ_INTERVIEW_JUDGE_PROMPT), ("user", user_msg)],
                    deadline_s=deadline,
                )
                text = str(res.content).strip() if res and res.content else ""
                if text.startswith("```"):
                    text = text.strip("`")
                    if text.startswith("json"):
                        text = text[4:]
                    text = text.strip()
                data = json.loads(text)
                import re as _re
                raw_id = str(data.get("misconception_id", "NONE")).strip().upper()
                match = _re.search(r'\b(ARR-\d{2}|REC-\d{2}|SORT-\d{2}|COMP-\d{2})\b', raw_id)
                misc_id = match.group(1) if match else ("NONE" if raw_id in ("", "NONE") else "NONE")
                sev = str(data.get("severity", "medium")).strip().lower()
                if sev not in VALID_SEVERITIES:
                    sev = "medium" if misc_id != "NONE" else "none"
                if misc_id != "NONE" and misc_id in OFFLINE_SEVERITY_MAP:
                    off_sev, _off_w = OFFLINE_SEVERITY_MAP[misc_id]
                    if SEVERITY_WEIGHT_MAP.get(off_sev, 0.0) > SEVERITY_WEIGHT_MAP.get(sev, 0.0):
                        sev = off_sev
                raw_delta = data.get("misconception_delta")
                try:
                    delta = int(round(float(raw_delta)))
                except (TypeError, ValueError):
                    delta = 0
                return {
                    "misconception_id": None if misc_id == "NONE" else misc_id,
                    "severity": sev if misc_id != "NONE" else "none",
                    "severity_weight": SEVERITY_WEIGHT_MAP.get(sev, 0.6),
                    "delta": delta,
                    "rationale": str(data.get("rationale", "")).strip()[:500],
                    "model_used": f"{provider}:{model_name}",
                    "offline": False,
                }
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                print(
                    f"  [quiz] Interview judging failed ({provider}:{model_name} "
                    f"attempt {attempt}/2): {exc}",
                    flush=True,
                )
                if note_rate_limit(provider, model_name, exc) is not None:
                    # This model's own 8k TPM bucket is empty; fail over NOW.
                    break

    # Deterministic offline grading: match key-point keywords in the answer.
    answer_lower = (learner_answer or "").lower()
    positive, misses = [], []
    for kp in key_points:
        words = [w for w in "".join(c if c.isalnum() else " " for c in kp.lower()).split() if len(w) > 3]
        if not words:
            continue
        hit = any(w in answer_lower for w in words[:12])
        (positive if hit else misses).append(kp)
    if not key_points:
        offline_passed, offline_sev = False, "medium"
        offline_reason = "No key points were provided; the fallback cannot verify the answer."
    elif not misses:
        offline_passed, offline_sev = True, "medium"
        offline_reason = "Offline grader: the answer mentions every required key point."
    elif len(positive) == 0:
        offline_passed, offline_sev = False, "high"
        offline_reason = "Offline grader: the answer misses every required key point."
    else:
        offline_passed, offline_sev = False, "medium"
        offline_reason = (
            f"Offline grader: the answer covers {len(positive)} of "
            f"{len(key_points)} key points; missed: {'; '.join(misses[:3])}"
        )
    delta = 0
    misc_id: Optional[str] = None
    if offline_passed and key_points:
        delta = clamp_delta(None, severity=offline_sev, direction=-1)  # decrease
    elif key_points:
        delta = clamp_delta(None, severity=offline_sev, direction=1)   # increase
    return {
        "misconception_id": misc_id,
        "severity": offline_sev,
        "severity_weight": SEVERITY_WEIGHT_MAP.get(offline_sev, 0.6),
        "delta": delta,
        "rationale": offline_reason,
        "model_used": "offline_keypoint_grader",
        "offline": True,
    }


def classify_question_misconception(
    problem: str,
    user_prompt: str,
    code_line: Optional[str] = None,
    concept: Optional[str] = None,
    variables: Optional[dict[str, Any]] = None,
    full_code: Optional[str] = None,
) -> Optional[str]:
    """Backward-compatible wrapper returning only the misconception ID string or None."""
    result = classify_misconception_structured(
        problem=problem,
        user_prompt=user_prompt,
        code_line=code_line,
        concept=concept,
        variables=variables,
        full_code=full_code,
    )
    return result.get("misconception_id")


def match_taxonomy_signatures(user_prompt: str) -> Optional[str]:
    """Pattern match user question against CS-education grounded taxonomy signatures."""
    q_lower = user_prompt.lower()
    
    # 1. Arrays & Two-Pointer Misconceptions
    if any(k in q_lower for k in [
        "slow pointer moves back", "slow pointer resets", "moves back to the start", "resets to start",
        "resets every time", "pointer jumps back", "both pointers", "left += 1 and right -= 1",
        "decrement together", "increment together", "uncoordinated", "moves back to 0"
    ]):
        return "ARR-04"
    if any(k in q_lower for k in [
        "left == target", "right == target", "instead of arr[left]", "compare left with target",
        "index instead of value", "left pointer with target", "compare index directly"
    ]):
        return "ARR-02"
    if any(k in q_lower for k in [
        "cross without bounds", "pointers pass each other", "left > right without check",
        "pointer crossing", "without checking left < right"
    ]):
        return "ARR-01"
    if any(k in q_lower for k in [
        "nums[len(nums)]", "off by one index", "0-indexed confusion", "index out of range",
        "inclusive vs exclusive", "high = len(", "arr[len(", "len(arr)", "indexerror"
    ]):
        return "ARR-03"
    if any(k in q_lower for k in [
        "slice modifies original", "slice reference", "subarray reference aliasing", "shallow copy mutates",
        "sub = arr[", "modify sub", "why doesn't the original arr", "slice doesn't", "update in place"
    ]):
        return "ARR-05"

    # 2. Recursion Misconceptions
    if any(k in q_lower for k in [
        "keep calling itself", "without checking if", "no base case", "without base case",
        "infinite recursion", "maximum recursion depth", "magic termination", "run forever",
        "why do we need a base case", "without any if", "base case after recursive call",
        "unreachable base case"
    ]):
        return "REC-01"
    if any(k in q_lower for k in [
        "missing return value", "base return jumps to caller", "doesn't return result up",
        "return value propagation", "intermediate call doesn't return", "forgetting return",
        "returns none", "not returning recursive result", "passive return"
    ]):
        return "REC-02"
    if any(k in q_lower for k in [
        "shared state across frames", "local variable shared globally", "stack frames share variables",
        "overwrites parent frame variable", "path not popped", "missing backtrack",
        "shared list", "single frame illusion", "mutates shared"
    ]):
        return "REC-03"
    if any(k in q_lower for k in [
        "branches run at same time", "parallel branch execution", "recursive calls run in parallel",
        "branches execute concurrently", "branches merge", "parallel branch"
    ]):
        return "REC-04"
    if any(k in q_lower for k in [
        "accumulator dropped", "backtracking forgets state", "fails to pass accumulator",
        "base returns 0 instead of acc", "drops accumulator", "accumulator not forwarded",
        "returns literal instead of acc", "loses accumulated"
    ]):
        return "REC-05"

    # 3. Sorting Misconceptions
    if any(k in q_lower for k in [
        "arr[i] = arr[j]", "without swap", "direct assignment", "destroy elements",
        "overwrite vs swap", "assigns directly instead of swap", "overwrites instead of swap",
        "shifts without holding key", "loses overwritten element"
    ]):
        return "SORT-02"
    if any(k in q_lower for k in [
        "already sorted after first pass", "sorted after one pass", "first pass sorts",
        "premature termination", "assumes sorted", "stops early", "terminates early"
    ]):
        return "SORT-03"
    if any(k in q_lower for k in [
        "partition boundary off by one", "lomuto pointer boundary", "hoare partition overlap",
        "partition boundary", "off by one in partition", "inclusive exclusive partition"
    ]):
        return "SORT-01"
    if any(k in q_lower for k in [
        "re-scans sorted part", "redundant loop traversal", "scans already sorted elements",
        "redundant inner loop", "loop boundary", "scan window", "shrinks from wrong end"
    ]):
        return "SORT-03"
    if any(k in q_lower for k in [
        "out of place vs in place", "merge instability", "overwrites buffer before merge",
        "in-place merge", "merge corruption", "drops tail"
    ]):
        return "SORT-04"
    if any(k in q_lower for k in [
        "pivot element overwrite", "pivot mutated during partition", "loses pivot pointer",
        "pivot index gets stale", "pivot gets stale", "stale pivot", "pivot moved",
        "wandering pivot", "pivot chase", "pivot slot", "pivot referenced after"
    ]):
        return "SORT-05"

    # 4. Complexity Misconceptions
    if any(k in q_lower for k in [
        "time complexity", "takes o(n)", "is o(n)", "does that mean binary search takes o("
    ]):
        return "COMP-01"

    return None
