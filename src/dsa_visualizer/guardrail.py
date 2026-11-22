"""Guardrail gate — LLM-verified DSA on-topic check (pipeline node 0).

The application only visualizes Data Structures & Algorithms problems, so
every session starts with a cheap gate: the LLM (walking the SAME canonical
provider/model chain used everywhere else — Groq gpt-oss-120b → gpt-oss-20b →
qwen3.8-27b, then the OpenRouter fallbacks, each model with its own ~8k TPM
bucket) decides whether the submitted text is a DSA problem or something else.

Failure semantics:
- Unreachable LLM (no keys / outage / all models dead): ``LLMUnavailableError``
  propagates so ``/session`` answers with the honest "LLM is off" 503 instead
  of silently visualizing something.
- Unusable REPLIES (parse hiccups) rotate through the remaining chain
  candidates; only if every reachable model gave unusable output do we
  fail OPEN (allow) — blocking a valid DSA problem on a formatting hiccup is
  worse UX than letting a rare off-topic input reach codegen.
- A rate-limited model is parked individually (its own cooldown) and the
  gate moves to the next candidate immediately.
"""

import json
import re

from dsa_visualizer.llm import (
    LLMUnavailableError,
    build_llm_targets,
    get_llm,
    invoke_with_deadline,
    is_model_cooled,
    note_rate_limit,
)

GUARDRAIL_DEADLINE_S = 8.0
GUARDRAIL_MAX_TOKENS = 120

DSA_ONLY_REJECTION_REASON = (
    "Only DSA problems are allowed — nothing else. I can only animate "
    "data-structures & algorithms problems (arrays, sorting, two pointers, "
    "hashing, graphs, trees, recursion, DP, ...). Please submit a DSA problem."
)

GUARDRAIL_SYSTEM_PROMPT = """You are the gatekeeper of a DSA visualization app. It ONLY
visualizes Data Structures & Algorithms problems: arrays, strings, sorting, searching,
two pointers, sliding window, hashing, stacks, queues, linked lists, trees, graphs,
heaps, recursion, dynamic programming, greedy, bit manipulation, and similar
LeetCode/HackerRank-style algorithm tasks.

Decide whether the user's text is such a problem (or a small variation: asking to
visualize/trace a specific algorithm, giving input/output examples, pasting code of
an algorithm to trace). Anything else — general chat, math homework without an
algorithmic trace, essays, web/app development, weather, trivia, people, history —
is NOT a DSA problem.

Respond ONLY with a JSON object: {"is_dsa": true|false, "reason": "<one short sentence>"}"""

GUARDRAIL_USER_TEMPLATE = """User input:
\"\"\"
{problem}
\"\"\"

Classify it. Respond ONLY with the JSON object."""


# --------------------------------------------------------------------------- #
# Gate 2: problem ↔ selected-concept match                                    #
# --------------------------------------------------------------------------- #

# The concepts the app can actually visualize (mirrors the UI dropdown).
SUPPORTED_CONCEPTS = ("recursion", "sorting", "arrays_two_pointer")

CONCEPT_LABELS = {
    "recursion": "Recursion",
    "sorting": "Sorting",
    "arrays_two_pointer": "Arrays / Two-pointer",
}

CONCEPT_MISMATCH_REASON_TMPL = (
    "This problem does not match the concept you selected ({selected_label}). "
    "It looks like a {best_label} problem — please select {best_label} and "
    "generate the visualization again."
)

CONCEPT_UNSUPPORTED_REASON_TMPL = (
    "This problem needs the '{best_concept}' concept, which is not available "
    "in our system right now. Supported concepts: {supported}. "
    "Please choose one of them."
)

CONCEPT_UNSUPPORTED_OTHER_REASON_TMPL = (
    "This problem needs a concept that is not available in our system right now "
    "(for example graphs, trees, linked lists or dynamic programming). "
    "Supported concepts: {supported}. Please choose one of them."
)

CONCEPT_AMBIGUOUS_REASON_TMPL = (
    "We could not confirm that this problem fits {selected_label}. "
    "Please rephrase the problem, or pick a different concept "
    "(supported: {supported})."
)

CONCEPT_MATCH_SYSTEM_PROMPT = """You are the concept gate of a DSA visualization app.
The app supports EXACTLY these concepts:

- recursion: recursion, base cases, recursive factorial/fibonacci/tree traversal, mutual recursion
- sorting: ordering a list/array (bubble, merge, quick, insertion, selection sort, custom comparators)
- arrays_two_pointer: arrays, two pointers, sliding window, hashing on arrays, pair/sum/target lookups

Given a DSA problem and the concept the learner SELECTED, decide whether the problem would
actually be solved USING that concept. A problem about sorting an array selected under
"recursion" is a mismatch even though it is a valid DSA problem.

Respond ONLY with a JSON object:
{"match": true|false, "best_concept": "<recursion|sorting|arrays_two_pointer|other>",
 "reason": "<one short sentence>"}
Use "other" for best_concept when NONE of the three supported concepts fits
(e.g. graphs, trees, linked lists, dynamic programming, heaps)."""

CONCEPT_MATCH_USER_TEMPLATE = """Selected concept: {concept}

Problem:
\"\"\"
{problem}
\"\"\"

Does the problem match the selected concept? Respond ONLY with the JSON object."""


def concept_key(concept: str) -> str:
    """Fold a concept spelling (aliases, case, slash form) onto a canonical key."""
    key = (concept or "").strip().lower()
    if key in {
        "arrays/two-pointer", "arrays", "array", "two-pointer", "two pointer",
        "arrays_two_pointer",
    }:
        return "arrays_two_pointer"
    if key in {"recursion", "recursive"}:
        return "recursion"
    if key in {"sorting", "sort"}:
        return "sorting"
    return key


def concept_rejection_reason(selected: str, best_concept: str | None) -> str:
    """Build the user-facing strip message for a concept-gate rejection.

    Two distinct cases the learner must be told apart:
    - the problem fits ANOTHER supported concept -> tell them which to select;
    - the problem needs a concept we do not ship -> say it is unavailable.
    """
    selected_key = concept_key(selected)
    selected_label = CONCEPT_LABELS.get(selected_key, selected or "the selected concept")
    supported_label = ", ".join(CONCEPT_LABELS[c] for c in SUPPORTED_CONCEPTS)
    best_key = concept_key(best_concept) if best_concept else ""

    if best_key in CONCEPT_LABELS and best_key != selected_key:
        return CONCEPT_MISMATCH_REASON_TMPL.format(
            selected_label=selected_label,
            best_label=CONCEPT_LABELS[best_key],
        )
    if best_key in CONCEPT_LABELS and best_key == selected_key:
        # Contradictory verdict (match=false but same concept): fall back to a
        # neutral rephrase hint instead of telling them to pick what they have.
        return CONCEPT_AMBIGUOUS_REASON_TMPL.format(
            selected_label=selected_label, supported=supported_label
        )
    if best_key in {"other", "", "none"}:
        # The model said "no supported concept fits" — name the categories.
        return CONCEPT_UNSUPPORTED_OTHER_REASON_TMPL.format(supported=supported_label)
    return CONCEPT_UNSUPPORTED_REASON_TMPL.format(
        best_concept=best_concept or "this", supported=supported_label
    )


def _parse_concept_verdict(text: str) -> dict | None:
    """Extract ``{match, best_concept, reason}`` from a reply; None when unusable."""
    if not text or not text.strip():
        return None
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("match"), bool):
        return None
    best = data.get("best_concept")
    return {
        "match": bool(data["match"]),
        "best_concept": str(best).strip().lower() if isinstance(best, str) and best.strip() else None,
        "reason": str(data.get("reason") or "").strip(),
    }


def classify_concept_match(problem: str, concept: str) -> dict:
    """Gate 2: does the problem actually get solved by the selected concept?

    Returns ``{"match": bool, "best_concept": str|None, "reason": str}``.
    Same failure semantics as :func:`classify_is_dsa`: walks the canonical
    chain, rotates past unusable replies, raises :class:`LLMUnavailableError`
    when NO model was reachable, and fails OPEN (match) if models replied but
    none produced usable JSON — a formatting hiccup must not block a valid
    problem.
    """
    problem = (problem or "").strip()
    concept = (concept or "").strip()
    if not problem or not concept:
        # Nothing to check against — caller decides (empty problem is already
        # rejected by gate 1; a missing concept means no selection to guard).
        return {"match": True, "best_concept": None, "reason": "no problem/concept to compare"}

    user_msg = CONCEPT_MATCH_USER_TEMPLATE.format(concept=concept, problem=problem)
    messages = [("system", CONCEPT_MATCH_SYSTEM_PROMPT), ("user", user_msg)]
    saw_reply = False
    last_error: BaseException | None = None

    for provider, model_name, opts in build_llm_targets():
        try:
            if provider and is_model_cooled(provider, model_name):
                continue
            llm = get_llm(
                temperature=0.0,
                max_tokens=GUARDRAIL_MAX_TOKENS,
                model=model_name,
                timeout=GUARDRAIL_DEADLINE_S,
                provider=provider or None,
                model_kwargs=opts or None,
            )
            response = invoke_with_deadline(llm, messages, deadline_s=GUARDRAIL_DEADLINE_S)
            if response and response.content:
                saw_reply = True
                verdict = _parse_concept_verdict(str(response.content))
                if verdict is not None:
                    return verdict
                print(
                    f"  [concept-guardrail] {provider}/{model_name} gave unusable JSON; trying next candidate...",
                    flush=True,
                )
        except Exception as exc:
            last_error = exc
            print(
                f"  [concept-guardrail] {provider}/{model_name} error: {exc}. Trying next candidate...",
                flush=True,
            )
            if provider and note_rate_limit(provider, model_name, exc) is not None:
                continue

    if last_error is not None and not saw_reply:
        raise LLMUnavailableError(
            f"LLM is off: could not reach any configured model for the concept guardrail "
            f"({', '.join(p + '/' + m for p, m, _ in build_llm_targets())}). Last error: {last_error}"
        )

    print("  [concept-guardrail] All candidates gave unusable output — failing OPEN.", flush=True)
    return {"match": True, "best_concept": None, "reason": "unusable replies — failed open"}


def _parse_verdict(text: str) -> bool | None:
    """Extract ``is_dsa`` from the reply; None when unusable."""
    if not text or not text.strip():
        return None
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except (json.JSONDecodeError, ValueError):
        return None
    if isinstance(data, dict) and isinstance(data.get("is_dsa"), bool):
        return data["is_dsa"]
    return None


def classify_is_dsa(problem: str) -> bool:
    """Return True only when the LLM gate approves the text as a DSA problem.

    Walks the canonical (provider, model, options) chain. Raises
    :class:`LLMUnavailableError` when no configured model could be reached at
    all; fails OPEN only if models replied but none produced usable JSON.
    """
    problem = (problem or "").strip()
    if not problem:
        # Empty input never reaches here (nodes.py rejects it first), but the
        # gate must not crash on it either.
        return False

    user_msg = GUARDRAIL_USER_TEMPLATE.format(problem=problem)
    messages = [("system", GUARDRAIL_SYSTEM_PROMPT), ("user", user_msg)]
    saw_reply = False
    last_error: BaseException | None = None

    for provider, model_name, opts in build_llm_targets():
        try:
            if provider and is_model_cooled(provider, model_name):
                continue  # this model's own TPM bucket is empty — next candidate
            llm = get_llm(
                temperature=0.0,
                max_tokens=GUARDRAIL_MAX_TOKENS,
                model=model_name,
                timeout=GUARDRAIL_DEADLINE_S,
                provider=provider or None,
                model_kwargs=opts or None,
            )
            response = invoke_with_deadline(llm, messages, deadline_s=GUARDRAIL_DEADLINE_S)
            if response and response.content:
                saw_reply = True
                verdict = _parse_verdict(str(response.content))
                if verdict is not None:
                    return verdict
                print(
                    f"  [guardrail] {provider}/{model_name} gave unusable JSON; trying next candidate...",
                    flush=True,
                )
        except Exception as exc:
            last_error = exc
            print(
                f"  [guardrail] {provider}/{model_name} error: {exc}. Trying next candidate...",
                flush=True,
            )
            if provider and note_rate_limit(provider, model_name, exc) is not None:
                continue  # rate-limited: park THIS model only, move on

    if last_error is not None and not saw_reply:
        # Every target was unreachable (network / keys / outage) — the honest
        # "LLM is off" failure, same as every other pipeline node.
        raise LLMUnavailableError(
            f"LLM is off: could not reach any configured model for the DSA guardrail "
            f"({', '.join(p + '/' + m for p, m, _ in build_llm_targets())}). Last error: {last_error}"
        )

    # Models replied but every reply was unusable — fail OPEN so a valid DSA
    # problem is never blocked by a formatting hiccup (logged for review).
    print("  [guardrail] All candidates gave unusable output — failing OPEN.", flush=True)
    return True
