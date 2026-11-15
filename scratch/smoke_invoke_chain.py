"""Smoke test: invoke_chain happy path, cooldown logic, and failover."""
import sys
import time

sys.path.insert(0, "src")
sys.path.insert(0, ".")

from dsa_visualizer.llm import (
    LLMUnavailableError,
    build_llm_targets,
    invoke_chain,
    is_model_cooled,
    note_rate_limit,
)

JSON_MSGS = [
    ("system", "You respond only with valid JSON."),
    ("user", 'Return exactly {"ok": true}'),
]

# 1. happy path: first target answers
t0 = time.time()
text, provider, model = invoke_chain(build_llm_targets(), JSON_MSGS,
                                     temperature=0.0, max_tokens=2000)
print(f"invoke_chain OK: {provider}/{model} in {time.time()-t0:.1f}s -> {text[:40]!r}")

# 2. cooldown unit checks
exc = Exception("Error code: 429 - Please try again in 12.5s")
secs = note_rate_limit("groq", "test-model", exc)
assert secs == 12.5, secs
assert is_model_cooled("groq", "test-model")
assert not is_model_cooled("groq", "other-model")
print("cooldown mark/inspect OK (12.5s parsed from Groq hint)")

exc2 = Exception("Error code: 429 - Provider returned error")
secs2 = note_rate_limit("openrouter", "m2", exc2)
assert secs2 == 20.0, secs2
exc3 = Exception("Connection timeout")
assert note_rate_limit("groq", "m3", exc3) is None
print("cooldown default(20s) + non-ratelimit ignored OK")

# 3. failover: a dead first target must fall through to the next model
fake = [
    ("groq", "definitely-not-a-model", {}),
    ("openrouter", "nvidia/nemotron-3.5-lightning:free", {}),
]
t0 = time.time()
text, provider, model = invoke_chain(fake, JSON_MSGS, temperature=0.0, max_tokens=2000)
print(f"failover OK: {provider}/{model} in {time.time()-t0:.1f}s")
assert provider == "openrouter"

# 4. exhausted chain raises LLMUnavailableError
try:
    invoke_chain([("groq", "definitely-not-a-model", {})], JSON_MSGS, max_tokens=100)
    print("FAIL: expected LLMUnavailableError")
except LLMUnavailableError as e:
    print(f"exhaustion raises LLMUnavailableError OK ({str(e)[:80]}...)")
