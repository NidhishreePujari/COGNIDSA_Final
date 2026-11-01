"""Create the LLM chat client used by every node.

We talk to OpenRouter (https://openrouter.ai) using the OpenAI-compatible
chat interface, which works out of the box with `langchain-openai`.

The client is hardened with retries + a generous token budget so that slow or
transient free-tier providers don't break the whole pipeline.
"""

import threading
import time

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI

from dsa_visualizer.config import settings

# Number of attempts per LLM call before giving up.
MAX_ATTEMPTS = 2
# Seconds to wait between attempts.
RETRY_DELAY = 1.0

# LLM deadlines: slow reasoning models regularly need > 15s, so attempt 1
# gets a 30s budget and a retried attempt gets 60s.
ATTEMPT_DEADLINES = {1: 30.0, 2: 60.0}
DEFAULT_ATTEMPT_DEADLINE = 60.0


class LLMUnavailableError(RuntimeError):
    """Raised when no configured LLM provider could actually be reached.

    This is distinct from "the LLM replied but its output was unusable":
    an unavailable LLM (missing/invalid key, network down, provider outage,
    persistent timeouts) must abort the session with an explicit
    "LLM is off" message instead of silently degrading to mock/template data.
    """


def invoke_with_deadline(llm, messages, deadline_s: float):
    """Call ``llm.invoke`` but HARD-STOP after ``deadline_s`` seconds.

    langchain-openai's ``request_timeout`` is not reliably enforced while a
    response body is being read (observed with langchain-openai 1.4.x: a
    stalled provider left ``httpx`` blocked in an SSL read far past the
    configured timeout, freezing the whole request). Running the call in a
    daemon thread and joining with a deadline guarantees the caller — and the
    HTTP endpoint it serves — always regains control.
    """
    outcome: dict = {}

    def _runner():
        try:
            outcome["value"] = llm.invoke(messages)
        except BaseException as exc:  # noqa: BLE001 - re-raised in caller thread
            outcome["error"] = exc

    worker = threading.Thread(target=_runner, daemon=True)
    worker.start()
    worker.join(deadline_s)
    if worker.is_alive():
        raise RuntimeError(f"LLM call exceeded its {deadline_s:.0f}s deadline")
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]


def get_llm(
    temperature: float = 0.2,
    max_tokens: int = 7000,
    model: str | None = None,
    timeout: float | None = None,
) -> BaseChatModel:
    """Return a configured LLM client based on the .env file."""
    model = model or settings.llm_model
    req_timeout = timeout if timeout is not None else 15.0

    if settings.is_groq_configured and (model == settings.groq_model or settings.llm_provider.lower() == "groq"):
        return ChatOpenAI(
            model=model,
            api_key=settings.groq_api_key,
            base_url="https://api.groq.com/openai/v1",
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=1,
            timeout=req_timeout,
            request_timeout=req_timeout,
        )

    if settings.llm_provider.lower() == "openrouter":
        return ChatOpenAI(
            model=model,
            api_key=settings.openrouter_api_key,
            base_url="https://openrouter.ai/api/v1",
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=1,                 # single internal retry for fast response
            timeout=req_timeout,
            request_timeout=req_timeout,   # responsive timeout so pipeline never hangs
            default_headers={
                "HTTP-Referer": "http://localhost",  # identifies your app to OpenRouter
                "X-Title": "DSA Visualizer",
            },
        )
    # Fallback: try a normal OpenAI-compatible endpoint with a local API key.
    return ChatOpenAI(model=model, temperature=temperature, max_tokens=max_tokens, timeout=req_timeout, request_timeout=req_timeout)


def ask_llm(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
    max_tokens: int = 7000,
    model: str | None = None,
    timeout: float | None = None,
) -> str:
    """Run a single LLM call with retries, returning the text reply.

    Provider order: Groq (qwen) is PRIMARY — low-latency and stable — and
    OpenRouter (``LLM_MODEL``) is the SECONDARY fallback. Every call first
    targets Groq (when GROQ_API_KEY is configured) and only touches
    OpenRouter after Groq has failed both attempts.

    Per-attempt deadlines (see ATTEMPT_DEADLINES): attempt 1 gets 30s,
    attempt 2 gets 60s. The ``timeout`` argument is intentionally superseded:
    hard-coding deadlines avoids the mismatch where a small explicit value
    would abort the HTTP request before the deadline thread-join could.
    """
    last_error = None
    target_models = [model or settings.llm_model]
    if settings.is_groq_configured and settings.groq_model not in target_models:
        # Groq is the PRIMARY provider (fast, stable); this keeps the
        # OpenRouter/LLM_MODEL entry as the secondary at the end of the list.
        target_models.insert(0, settings.groq_model)

    for current_model in target_models:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            attempt_deadline = ATTEMPT_DEADLINES.get(attempt, DEFAULT_ATTEMPT_DEADLINE)
            try:
                llm = get_llm(
                    temperature=temperature,
                    max_tokens=max_tokens,
                    model=current_model,
                    timeout=attempt_deadline,
                )
                response = invoke_with_deadline(
                    llm,
                    [
                        ("system", system_prompt),
                        ("user", user_prompt),
                    ],
                    deadline_s=attempt_deadline,
                )
                if response and response.content:
                    return str(response.content)
            except Exception as exc:  # transient API / network / timeout errors
                last_error = exc
                print(
                    f"  LLM call ({current_model}) failed (attempt {attempt}/{MAX_ATTEMPTS}): {exc}",
                    flush=True,
                )
                if attempt < MAX_ATTEMPTS:
                    time.sleep(RETRY_DELAY)

    raise LLMUnavailableError(
        f"LLM is off: could not reach any configured model {target_models} "
        f"after {MAX_ATTEMPTS} attempts each. Last error: {last_error}"
    )
