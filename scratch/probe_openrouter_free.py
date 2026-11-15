"""Probe candidate OpenRouter :free models for the fallback chain."""
import sys
import time

sys.path.insert(0, "src")
sys.path.insert(0, ".")

from dsa_visualizer.llm import get_llm, invoke_with_deadline

candidates = [
    ("openrouter", "google/gemma-4-31b-it:free"),
    ("openrouter", "google/gemma-4-26b-a4b-it:free"),
    ("openrouter", "nvidia/nemotron-3.5-super-vl:free"),
    ("openrouter", "liquid/lfm-2.5-2.6b:free"),
    ("openrouter", "thinkingmachines/inkling-2-small:free"),
    ("openrouter", "cohere/north-mini-code:free"),
]

for provider, model in candidates:
    t0 = time.time()
    try:
        llm = get_llm(temperature=0.0, max_tokens=2000, model=model,
                      timeout=30.0, provider=provider)
        res = invoke_with_deadline(
            llm,
            [("system", "Respond only with valid JSON."),
             ("user", 'Return exactly {"ok": true}')],
            deadline_s=30.0,
        )
        content = str(res.content or "").strip()
        print(f"OK   {model:44} {time.time()-t0:5.1f}s  head={content[:40]!r}", flush=True)
    except Exception as exc:
        print(f"FAIL {model:44} {time.time()-t0:5.1f}s  {str(exc)[:110]}", flush=True)
