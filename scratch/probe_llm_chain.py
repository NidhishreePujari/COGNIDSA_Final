"""Probe every target in the canonical LLM chain once.

For each (provider, model) reports: latency, content emptiness, token usage,
whether hidden reasoning leaked into content, and structured-JSON viability
(response_format json_object on Groq).
"""
import json
import sys
import time

sys.path.insert(0, "src")
sys.path.insert(0, ".")

from dsa_visualizer.llm import build_llm_targets, get_llm, invoke_with_deadline

SYS = "You respond ONLY with a valid JSON object."
USER = 'Return exactly this JSON object: {"ok": true, "answer": 42}'

results = []
for provider, model, opts in build_llm_targets():
    t0 = time.time()
    row = {"provider": provider, "model": model, "opts": opts}
    try:
        llm = get_llm(
            temperature=0.0,
            max_tokens=7000,
            model=model,
            timeout=30.0,
            provider=provider,
            model_kwargs=({**opts, "response_format": {"type": "json_object"}}
                          if provider == "groq" else opts or None),
        )
        res = invoke_with_deadline(llm, [("system", SYS), ("user", USER)], deadline_s=30.0)
        content = str(res.content or "").strip()
        row["latency_s"] = round(time.time() - t0, 1)
        row["content_len"] = len(content)
        row["content_head"] = content[:80]
        row["reasoning_leak"] = "analysis" in content.lower() or content.lower().startswith("<think")
        row["additional_kwargs_keys"] = sorted(k for k in getattr(res, "additional_kwargs", {}) if k != "token_usage")
        usage = getattr(res, "usage_metadata", None) or {}
        row["tokens"] = {k: usage.get(k) for k in ("input_tokens", "output_tokens", "total_tokens")}
        try:
            json.loads(content)
            row["json_ok"] = True
        except Exception as e:
            row["json_ok"] = f"parse fail: {str(e)[:60]}"
    except Exception as exc:
        row["latency_s"] = round(time.time() - t0, 1)
        row["error"] = str(exc)[:220]
    results.append(row)
    print(json.dumps(row, ensure_ascii=False), flush=True)

print("\n=== SUMMARY ===")
for r in results:
    status = "OK" if "error" not in r else "FAIL"
    print(f"{status:4} {r['provider']:10} {r['model']:42} {r.get('latency_s','?')}s")
