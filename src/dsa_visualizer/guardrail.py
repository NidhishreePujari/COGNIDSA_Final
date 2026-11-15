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
