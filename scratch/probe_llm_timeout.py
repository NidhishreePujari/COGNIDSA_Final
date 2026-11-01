"""Probe: does ask_llm honor its timeout? Which provider is configured?"""
import sys, time
sys.path.insert(0, "src"); sys.path.insert(0, ".")

from dsa_visualizer.config import settings
print("provider:", settings.llm_provider, "| model:", settings.llm_model,
      "| groq_configured:", settings.is_groq_configured, "| groq_model:", settings.groq_model)

import langchain_openai
print("langchain_openai version:", getattr(langchain_openai, "__version__", "?"))

t = time.time()
try:
    from dsa_visualizer.llm import ask_llm
    reply = ask_llm("You are terse.", "Say OK.", temperature=0.0, timeout=8.0)
    print(f"ask_llm OK in {time.time()-t:.1f}s: {reply[:40]!r}")
except Exception as e:
    print(f"ask_llm FAILED in {time.time()-t:.1f}s: {type(e).__name__}: {e}")
print("PROBE DONE")
