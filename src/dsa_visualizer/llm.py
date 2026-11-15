"""Create the LLM chat client used by every node.

Canonical provider/model chain — every LLM call site (codegen, explainer,
tutor chat, misconception classifier, test-suite generation, quiz generation,
interview judge) walks this exact sequence:

    1. groq        openai/gpt-oss-120b                       (reasoning_effort="low")
    2. groq        openai/gpt-oss-20b                        (reasoning_effort="low")
    3. groq        qwen/qwen3.8-27b
    4. openrouter  nvidia/nemotron-3.5-lightning:free
    5. openrouter  qwen/qwen3.8-27b:free
    6. openrouter  meta-llama/llama-3.3-70b-instruct:free    (non-reasoning)
    7. openrouter  meta-llama/llama-3.2-3b-instruct:free     (non-reasoning)

Rate-limit model: each Groq model has its OWN ~8,000 tokens-per-minute
budget (they do NOT share a bucket). When one model answers HTTP 429, only
THAT model is parked for its Retry-After window — the chain immediately
fails over to the next candidate. If every candidate is exhausted, one
last-resort pass retries the parked models once their cooldown expires.

The gpt-oss models are reasoning-capable and burn completion tokens on
hidden chain-of-thought (the failure mode that killed nemotron calls), so
they always run with ``reasoning_effort: "low"`` while keeping a large
``max_tokens`` so reasoning + final JSON both fit.

The client is hardened with retries + per-attempt deadlines so that slow or
transient free-tier providers don't break the whole pipeline.
"""

import json
import os
import re
import threading
import time
from pathlib import Path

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

# Ordered Groq chain (primary provider). Override with GROQ_MODEL_CHAIN="a,b,c".
GROQ_MODEL_CHAIN = [
    m.strip() for m in os.getenv(
        "GROQ_MODEL_CHAIN",
        "openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3.8-27b",
    ).split(",") if m.strip()
]

# Ordered OpenRouter chain (secondary provider). OPENROUTER_MODEL_CHAIN overrides
# the tail; settings.llm_model stays in front for back-compat with LLM_MODEL.
# NOTE: verified live on 2026-11-11 against the OpenRouter /models feed — the old
# `:free` slugs (qwen3.8-27b:free, llama-3.3-70b:free, llama-3.2-3b:free) now
# return 404 "unavailable for free" and were replaced by the slugs below.
OPENROUTER_MODEL_CHAIN = [
    m.strip() for m in os.getenv(
        "OPENROUTER_MODEL_CHAIN",
        "nvidia/nemotron-3.5-lightning:free,nvidia/nemotron-3.5-super-vl:free,"
        "google/gemma-4-31b-it:free,google/gemma-4-26b-a4b-it:free,"
        "cohere/north-mini-code:free,liquid/lfm-2.5-2.6b:free",
    ).split(",") if m.strip()
]

# Extra model kwargs applied per target (gpt-oss reasoning-channel control).
def _target_options(model: str) -> dict:
    if model.startswith("openai/gpt-oss"):
        return {"reasoning_effort": "low"}
    return {}


def build_llm_targets() -> "list[tuple[str, str, dict]]":
    """Canonical (provider, model, options) candidates in strict order.

    Groq first (three models, each with its own ~8k TPM bucket), then the
    OpenRouter fallback chain. Override the Groq part with GROQ_MODEL_CHAIN.

    A caller-set rotation offset (see :func:`set_target_rotation`) rotates the
    GROQ block so long batch runs spread daily token budgets evenly across
    the three models instead of burning out the first one. Default 0 keeps
    the strict canonical order.
    """
    groq = [("groq", m, _target_options(m)) for m in GROQ_MODEL_CHAIN]
    if _target_rotation_offset and len(groq) > 1:
        k = _target_rotation_offset % len(groq)
        groq = groq[k:] + groq[:k]
    targets: list[tuple[str, str, dict]] = groq if settings.is_groq_configured else []
    if settings.is_openrouter_configured:
        chain = list(OPENROUTER_MODEL_CHAIN)
        if settings.llm_model and settings.llm_model in chain:
            chain.remove(settings.llm_model)
            chain.insert(0, settings.llm_model)
        for m in chain:
            targets.append(("openrouter", m, _target_options(m)))
    return targets


# ---------------------------------------------------------------------------
# Per-model rate-limit cooldown ("groq/openai/gpt-oss-120b" -> epoch seconds).
# Each Groq model has its own TPM bucket, so cooldowns are per (provider, model).
# ---------------------------------------------------------------------------
_model_cooldown: dict[str, float] = {}
_cooldown_lock = threading.Lock()

_COOLDOWN_CAP_S = 60.0          # never park a model longer than this
_COOLDOWN_DEFAULT_S = 20.0      # 429 without a parseable retry hint


def _cooldown_key(provider: str, model: str) -> str:
    return f"{provider}/{model}"


def note_rate_limit(provider: str, model: str, exc: BaseException) -> float | None:
    """Park ``provider/model`` when ``exc`` looks like a rate-limit error.

    Parses Groq's "Please try again in 5.318s", HTTP "Retry-After" hints and
    falls back to a sane default. Returns the cooldown seconds applied
    (``None`` when the error was NOT a rate-limit error).
    """
    text = str(exc)
    seconds: float | None = None
    m = re.search(r"try again in\s*([\d.]+)s", text, re.IGNORECASE)
    if m:
        seconds = float(m.group(1))
    else:
        m = re.search(r"retry[- ]after\D{0,5}(\d+(?:\.\d+)?)", text, re.IGNORECASE)
        if m:
            seconds = float(m.group(1))
    is_rate_limit = (
        seconds is not None
        or "429" in text
        or "rate limit" in text.lower()
        or "ratelimit" in text.lower()
    )
    if not is_rate_limit:
        return None
    if seconds is None:
        seconds = _COOLDOWN_DEFAULT_S
    seconds = min(seconds, _COOLDOWN_CAP_S)
    with _cooldown_lock:
        _model_cooldown[_cooldown_key(provider, model)] = time.monotonic() + seconds
    return seconds


def is_model_cooled(provider: str, model: str, now: float | None = None) -> bool:
    """True while ``provider/model`` is parked by a rate-limit cooldown."""
    with _cooldown_lock:
        until = _model_cooldown.get(_cooldown_key(provider, model), 0.0)
    return (time.monotonic() if now is None else now) < until


def _clear_expired_cooldowns() -> None:
    with _cooldown_lock:
        now = time.monotonic()
        for key in [k for k, until in _model_cooldown.items() if until <= now]:
            del _model_cooldown[key]


# ---------------------------------------------------------------------------
# Client-side Groq budget accounting (TPM rolling window, TPD daily) + pace
# mode. Limits are per model per ORGANIZATION (verified 2026-11: free plan
# gives each Groq text model 30 RPM / 1k RPD / 8k TPM / 200k TPD), so batch
# runs must pace themselves instead of relying on reactive 429 failover.
# Env knobs:
#   COGNIDSA_LLM_PACE=1         sleep through short TPM windows instead of
#                               degrading to the next provider (batch runs)
#   COGNIDSA_LLM_BUDGET_PATH    persist the daily ledger to this JSON file
#   GROQ_TPM_LIMIT / GROQ_TPD_LIMIT / GROQ_RPM_LIMIT   override the defaults
# ---------------------------------------------------------------------------
_GROQ_TPM_LIMIT = int(os.getenv("GROQ_TPM_LIMIT", "8000"))
_GROQ_TPD_LIMIT = int(os.getenv("GROQ_TPD_LIMIT", "200000"))
_GROQ_RPM_LIMIT = int(os.getenv("GROQ_RPM_LIMIT", "30"))
_PROJECTED_TOKENS_FLOOR = int(os.getenv("GROQ_PROJECTED_TOKENS", "2000"))
_PACE_MAX_WAIT_S = float(os.getenv("COGNIDSA_LLM_PACE_MAX_WAIT", "75"))

_target_rotation_offset = 0
_budget_lock = threading.Lock()
# key -> [(monotonic_ts, tokens)] events inside the current rolling minute
_minute_window: "dict[str, list[tuple[float, int]]]" = {}
# utc date -> key -> {"tokens": int, "requests": int}
_daily_ledger: "dict[str, dict[str, dict[str, int]]]" = {}
_daily_loaded = False
_last_tokens: "dict[str, int]" = {}  # key -> last measured total tokens


def set_target_rotation(offset: int) -> None:
    """Rotate the Groq block of the canonical target chain by ``offset``.

    Batch runners call this with ``case_index % len(models)`` so daily token
    budgets burn evenly across the three Groq models. 0 restores the strict
    canonical order (production default).
    """
    global _target_rotation_offset
    _target_rotation_offset = max(0, int(offset))


def _budget_key(provider: str, model: str) -> str:
    return f"{provider}/{model}"


def _pace_mode() -> bool:
    return os.getenv("COGNIDSA_LLM_PACE", "").strip().lower() in ("1", "true", "yes")


def _budget_path() -> str | None:
    return os.getenv("COGNIDSA_LLM_BUDGET_PATH") or None


def _load_daily_ledger() -> None:
    global _daily_loaded
    if _daily_loaded:
        return
    _daily_loaded = True
    path = _budget_path()
    if not path:
        return
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            _daily_ledger.update(raw)
    except Exception:
        pass  # missing/corrupt ledger just starts fresh


def _save_daily_ledger() -> None:
    path = _budget_path()
    if not path:
        return
    try:
        Path(path).write_text(json.dumps(_daily_ledger, indent=2), encoding="utf-8")
    except Exception:
        pass  # accounting must never break the LLM call itself


def _prune_minute_window(key: str, now: float) -> None:
    events = _minute_window.get(key)
    if events:
        _minute_window[key] = [e for e in events if now - e[0] < 60.0]


def record_llm_usage(provider: str, model: str, total_tokens: int) -> None:
    """Account a served call's tokens against the per-model TPM window and
    the org-level daily ledger. Only successful (billed) calls are recorded —
    429s are rejected before tokens are consumed."""
    if not provider or provider != "groq" or not total_tokens:
        return
    key = _budget_key(provider, model)
    now = time.monotonic()
    with _budget_lock:
        _load_daily_ledger()
        _prune_minute_window(key, now)
        _minute_window.setdefault(key, []).append((now, int(total_tokens)))
        _last_tokens[key] = int(total_tokens)
        day = _daily_ledger.setdefault(time.strftime("%Y-%m-%d", time.gmtime()), {})
        entry = day.setdefault(key, {"tokens": 0, "requests": 0})
        entry["tokens"] += int(total_tokens)
        entry["requests"] += 1
        _save_daily_ledger()


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "") or default)
    except ValueError:
        return default


def budget_gate(provider: str, model: str) -> "tuple[str, float]":
    """Proactive pre-call check against measured/ledgered usage.

    Returns ``(status, wait_s)`` where status is ``"ok"``, ``"tpm"`` (the
    rolling-minute window is full; ``wait_s`` is when it frees up) or
    ``"tpd"`` (the model's daily token budget is exhausted; waiting will not
    help today). Non-Groq providers are always ``"ok"``.
    """
    if provider != "groq":
        return ("ok", 0.0)
    tpm_limit = _env_int("GROQ_TPM_LIMIT", 8000)
    tpd_limit = _env_int("GROQ_TPD_LIMIT", 200000)
    rpm_limit = _env_int("GROQ_RPM_LIMIT", 30)
    floor = _env_int("GROQ_PROJECTED_TOKENS", 2000)
    key = _budget_key(provider, model)
    now = time.monotonic()
    with _budget_lock:
        _load_daily_ledger()
        day = _daily_ledger.get(time.strftime("%Y-%m-%d", time.gmtime()), {})
        daily_tokens = int(day.get(key, {}).get("tokens", 0))
        projected = max(_last_tokens.get(key, 0), floor)
        if daily_tokens + projected > tpd_limit:
            return ("tpd", float("inf"))
        _prune_minute_window(key, now)
        events = _minute_window.get(key, [])
        window_tokens = sum(t for _, t in events)
        if len(events) + 1 <= rpm_limit and window_tokens + projected <= tpm_limit:
            return ("ok", 0.0)
        # Walk events oldest-first and find when enough of the window expires.
        acc = 0
        for ts, tokens in sorted(events, key=lambda e: e[0]):
            acc += tokens
            if window_tokens - acc + projected <= tpm_limit:
                return ("tpm", max(0.0, ts + 60.0 - now))
        return ("tpm", 60.0)  # window entirely full of heavy calls


def budget_wait(provider: str, model: str) -> bool:
    """In pace mode, sleep through a short TPM window for this model.

    Returns True when the caller should RE-TRY the same target after the
    sleep; False means "move on" (pace mode off, TPD exhausted, or the wait
    exceeds the cap). Never sleeps in default production mode.
    """
    status, wait_s = budget_gate(provider, model)
    if status == "ok":
        return True
    if not _pace_mode() or status != "tpm" or wait_s > _PACE_MAX_WAIT_S:
        return False
    time.sleep(wait_s + 0.05)
    return budget_gate(provider, model)[0] == "ok"


def daily_budget_snapshot() -> "dict[str, dict[str, int]]":
    """Today's per-model {tokens, requests} from the ledger (for pre-flight)."""
    with _budget_lock:
        _load_daily_ledger()
        return dict(_daily_ledger.get(time.strftime("%Y-%m-%d", time.gmtime()), {}))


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
    provider: str | None = None,
    model_kwargs: dict | None = None,
) -> BaseChatModel:
    """Return a configured LLM client based on the .env file.

    ``provider`` pins the endpoint explicitly (used by the canonical chain);
    when omitted it is inferred from the model name / settings as before.
    gpt-oss models on Groq automatically get ``reasoning_effort: "low"``.
    """
    model = model or settings.llm_model
    req_timeout = timeout if timeout is not None else 15.0
    merged_kwargs = dict(model_kwargs or {})
    eff_provider = (provider or "").lower()
    if not eff_provider:
        if settings.is_groq_configured and (
            model in GROQ_MODEL_CHAIN
            or model == settings.groq_model
            or settings.llm_provider.lower() == "groq"
        ):
            eff_provider = "groq"
        elif settings.llm_provider.lower() == "openrouter":
            eff_provider = "openrouter"

    if (eff_provider == "groq" and settings.is_groq_configured
            and model.startswith("openai/gpt-oss")):
        merged_kwargs.setdefault("reasoning_effort", "low")
    # langchain-openai exposes reasoning_effort as a first-class parameter —
    # passing it via model_kwargs raises a UserWarning, so extract it.
    reasoning_effort = merged_kwargs.pop("reasoning_effort", None)
    reasoning_kw = {"reasoning_effort": reasoning_effort} if reasoning_effort else {}

    if eff_provider == "groq" and settings.is_groq_configured:
        return ChatOpenAI(
            model=model,
            api_key=settings.groq_api_key,
            base_url="https://api.groq.com/openai/v1",
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=1,
            timeout=req_timeout,
            request_timeout=req_timeout,
            model_kwargs=merged_kwargs,
            **reasoning_kw,
        )

    if eff_provider == "openrouter" or settings.llm_provider.lower() == "openrouter":
        return ChatOpenAI(
            model=model,
            api_key=settings.openrouter_api_key,
            base_url="https://openrouter.ai/api/v1",
            temperature=temperature,
            max_tokens=max_tokens,
            max_retries=1,                 # single internal retry for fast response
            timeout=req_timeout,
            request_timeout=req_timeout,   # responsive timeout so pipeline never hangs
            model_kwargs=merged_kwargs,
            **reasoning_kw,
            default_headers={
                "HTTP-Referer": "http://localhost",  # identifies your app to OpenRouter
                "X-Title": "DSA Visualizer",
            },
        )
    # Fallback: try a normal OpenAI-compatible endpoint with a local API key.
    return ChatOpenAI(
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=req_timeout,
        request_timeout=req_timeout,
        model_kwargs=merged_kwargs,
        **reasoning_kw,
    )


def invoke_chain(
    targets: "list[tuple[str, str, dict]]",
    messages,
    temperature: float = 0.2,
    max_tokens: int = 7000,
) -> tuple[str, str, str]:
    """Run the canonical (provider, model, options) chain with deadline + 429 handling.

    Walks every target in order. A target parked by a rate-limit cooldown is
    skipped immediately (its own TPM bucket is empty — the OTHER Groq models
    still have budget). If the whole chain fails but some models were parked,
    one last-resort pass waits out the shortest cooldowns (capped) and tries
    them once more.

    Returns ``(text, provider, model)`` or raises :class:`LLMUnavailableError`.
    """
    _clear_expired_cooldowns()
    last_error: BaseException | None = None
    parked: list[tuple[str, str, dict, float]] = []  # (provider, model, opts, wait_s)

    for provider, model_name, opts in targets:
        if provider and is_model_cooled(provider, model_name):
            with _cooldown_lock:
                wait = max(0.0, _model_cooldown.get(_cooldown_key(provider, model_name), 0.0) - time.monotonic())
            parked.append((provider, model_name, opts, wait))
            print(f"  LLM skip {provider}/{model_name} (rate-limit cooldown {wait:.0f}s)", flush=True)
            continue
        if provider and not budget_wait(provider, model_name):
            status, wait_s = budget_gate(provider, model_name)
            reason = "daily token budget" if status == "tpd" else f"TPM window ({wait_s:.0f}s)"
            print(f"  LLM skip {provider}/{model_name} (budget: {reason})", flush=True)
            continue
        for attempt in range(1, MAX_ATTEMPTS + 1):
            attempt_deadline = ATTEMPT_DEADLINES.get(attempt, DEFAULT_ATTEMPT_DEADLINE)
            try:
                llm = get_llm(
                    temperature=temperature,
                    max_tokens=max_tokens,
                    model=model_name,
                    timeout=attempt_deadline,
                    provider=provider or None,
                    model_kwargs=opts or None,
                )
                response = invoke_with_deadline(llm, messages, deadline_s=attempt_deadline)
                if response and response.content:
                    um = getattr(response, "usage_metadata", None)
                    if um and um.get("total_tokens"):
                        record_llm_usage(provider, model_name, int(um["total_tokens"]))
                    return str(response.content), provider, model_name
                raise RuntimeError("empty LLM response")
            except Exception as exc:  # transient API / network / timeout errors
                last_error = exc
                print(
                    f"  LLM call ({provider}/{model_name}) failed (attempt {attempt}/{MAX_ATTEMPTS}): {exc}",
                    flush=True,
                )
                cooldown = note_rate_limit(provider, model_name, exc) if provider else None
                if cooldown is not None:
                    # This model's own TPM bucket is empty; fail over NOW — the
                    # next Groq model has a separate 8k window.
                    break
                if attempt < MAX_ATTEMPTS:
                    time.sleep(RETRY_DELAY)

    # Last resort: every target failed, but some were merely rate-limited.
    # Wait out (bounded) the shortest cooldowns and retry each parked model once.
    for provider, model_name, opts, wait in sorted(parked, key=lambda t: t[3]):
        if wait > _COOLDOWN_CAP_S:
            continue
        if wait > 0:
            time.sleep(wait)
        try:
            llm = get_llm(
                temperature=temperature,
                max_tokens=max_tokens,
                model=model_name,
                timeout=DEFAULT_ATTEMPT_DEADLINE,
                provider=provider or None,
                model_kwargs=opts or None,
            )
            response = invoke_with_deadline(llm, messages, deadline_s=DEFAULT_ATTEMPT_DEADLINE)
            if response and response.content:
                return str(response.content), provider, model_name
        except Exception as exc:
            last_error = exc
            print(f"  LLM last-resort retry ({provider}/{model_name}) failed: {exc}", flush=True)

    raise LLMUnavailableError(
        f"LLM is off: could not reach any configured model in the chain "
        f"({', '.join(p + '/' + m for p, m, _ in targets)}). Last error: {last_error}"
    )


def ask_llm(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
    max_tokens: int = 7000,
    model: str | None = None,
    timeout: float | None = None,
) -> str:
    """Run a single LLM call with retries, returning the text reply.

    Provider order is the canonical chain (see ``build_llm_targets``): the
    three Groq models are PRIMARY — each with its own ~8k TPM budget — and
    OpenRouter is the SECONDARY fallback. An explicit ``model`` argument is
    tried first for back-compat, then the canonical chain.

    Per-attempt deadlines: attempt 1 gets 30s, attempt 2 gets 60s. The
    ``timeout`` argument is intentionally superseded: hard-coding deadlines
    avoids the mismatch where a small explicit value would abort the HTTP
    request before the deadline thread-join could.
    """
    targets = build_llm_targets()
    if model:
        # Explicit model first (back-compat for callers that pin a model),
        # then the canonical chain without duplicates.
        chain = [(p, m, o) for (p, m, o) in targets if m != model]
        targets = [(None, model, {})] + chain
    text, _, _ = invoke_chain(targets, [("system", system_prompt), ("user", user_prompt)],
                              temperature=temperature, max_tokens=max_tokens)
    return text
