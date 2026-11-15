"""Metric 1 — Misconception Detection Macro F1.

Replays every frozen case's runner summary through the production detector
(tutor.analyze_test_submission — the exact call /test/evaluate makes) and
scores the predicted misconception against the frozen label.

Report: per-class precision/recall/F1 + macro average, printed and written to
eval/results/metric1_misconception_f1.json.

Rate-limit discipline (see plan: groq-rate-limit-pacing.md):
- sets COGNIDSA_LLM_PACE=1 so budget-blocked calls WAIT instead of degrading
  to the offline regex fallback,
- rotates the Groq target order per case so daily token budgets burn evenly
  across the three Groq models,
- checkpoints predictions after every case and resumes cleanly (only online
  completions are reused; offline-fallback cases are re-run),
- pre-flight gate: refuses to start when projected usage exceeds the models'
  remaining daily token budget (Groq limits are org-level — the live app
  shares them).
"""
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

# Pace mode + persistent daily ledger BEFORE any dsa_visualizer import uses them.
os.environ["COGNIDSA_LLM_PACE"] = "1"
os.environ.setdefault("COGNIDSA_LLM_BUDGET_PATH", str(ROOT / "eval" / "llm_budget.json"))

from dsa_visualizer import llm as llm_mod  # noqa: E402
from dsa_visualizer.tutor import analyze_test_submission  # noqa: E402

FIXTURE = ROOT / "eval" / "fixtures" / "misconception_cases.json"
OUT = ROOT / "eval" / "results" / "metric1_misconception_f1.json"
CHECKPOINT = ROOT / "eval" / "results" / "metric1_checkpoint.json"
_TPD_LIMIT = int(os.getenv("GROQ_TPD_LIMIT", "200000"))
_TOKEN_ESTIMATE = int(os.getenv("GROQ_PROJECTED_TOKENS", "2000"))


def _today_utc() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def _load_checkpoint() -> dict[str, dict]:
    """Same-day online completions only — offline cases are re-run."""
    try:
        raw = json.loads(CHECKPOINT.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if raw.get("date") != _today_utc():
        return {}
    return {e["id"]: e for e in raw.get("entries", []) if not e.get("offline")}


def _save_checkpoint(entries: list[dict]) -> None:
    try:
        CHECKPOINT.write_text(json.dumps(
            {"date": _today_utc(), "entries": entries}, indent=2), encoding="utf-8")
    except Exception:
        pass


def _preflight_gate(n_to_run: int) -> bool:
    """Warn/abort when projected usage does not fit the remaining daily budget."""
    per_model = -(-n_to_run // 3) * _TOKEN_ESTIMATE  # ceil-rotated projection
    ledger = llm_mod.daily_budget_snapshot()
    ok = True
    for model in llm_mod.GROQ_MODEL_CHAIN:
        used = ledger.get(f"groq/{model}", {}).get("tokens", 0)
        projected = used + per_model
        pct = projected / _TPD_LIMIT
        note = ""
        if pct > 1.0:
            ok = False
            note = "  ABORT: exceeds the model's daily token budget"
        elif pct > 0.8:
            note = "  WARNING: >80% of the model's daily token budget"
        print(f"  pre-flight {model}: today {used} tokens, projected +{per_model} "
              f"= {pct:.0%} of {_TPD_LIMIT}{note}")
    return ok


def main() -> int:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    cases = data["cases"]
    classes = sorted({c["expected_misconception"] for c in cases})
    done = _load_checkpoint()

    todo = [c for c in cases if c["id"] not in done]
    print(f"Replaying {len(cases)} cases through analyze_test_submission "
          f"({len(classes)} classes); {len(done)} resumed from today's checkpoint, "
          f"{len(todo)} to run...")
    if not _preflight_gate(len(todo)):
        print("Pre-flight gate refused the run — wait for the daily token reset.")
        return 1

    predictions = list(done.values())
    for idx, case in enumerate(cases):
        if case["id"] in done:
            continue
        # Even Groq rotation: case i starts its target chain at model i % 3.
        llm_mod.set_target_rotation(idx % 3)
        t0 = time.time()
        diag = None
        try:
            diag = analyze_test_submission(
                problem=case["problem"],
                concept=case["concept"],
                code=case["code"],
                summary=case["runner_summary"],
            )
            predicted = diag.get("misconception_id") or "NONE"
            if predicted not in classes:
                predicted = "NONE"  # guard against stray IDs
        except Exception as exc:  # detector itself crashed — count as wrong
            predicted = f"ERROR:{type(exc).__name__}"
        predictions.append({
            "id": case["id"],
            "expected": case["expected_misconception"],
            "predicted": predicted,
            "model_used": diag.get("model_used") if isinstance(diag, dict) else None,
            "offline": diag.get("offline") if isinstance(diag, dict) else None,
            "latency_s": round(time.time() - t0, 2),
        })
        done[case["id"]] = predictions[-1]
        _save_checkpoint(predictions)
        mark = "OK " if predicted == case["expected_misconception"] else "MISS"
        print(f"  {mark} {case['id']:12s} expected={case['expected_misconception']:8s} "
              f"predicted={predicted:8s} ({predictions[-1]['latency_s']}s)")

    tp = defaultdict(int); fp = defaultdict(int); fn = defaultdict(int)
    for p in predictions:
        if p["predicted"] == p["expected"]:
            tp[p["expected"]] += 1
        else:
            fp[p["predicted"]] += 1
            fn[p["expected"]] += 1

    per_class = {}
    f1s = []
    for cls in classes:
        prec = tp[cls] / (tp[cls] + fp[cls]) if (tp[cls] + fp[cls]) else 0.0
        rec = tp[cls] / (tp[cls] + fn[cls]) if (tp[cls] + fn[cls]) else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        per_class[cls] = {"support": tp[cls] + fn[cls], "precision": round(prec, 4),
                          "recall": round(rec, 4), "f1": round(f1, 4)}
        f1s.append(f1)
    macro_f1 = sum(f1s) / len(f1s) if f1s else 0.0
    accuracy = sum(1 for p in predictions if p["predicted"] == p["expected"]) / len(predictions)
    n_online = sum(1 for p in predictions if not p.get("offline"))

    result = {
        "metric": "Misconception Detection — Macro F1",
        "n_cases": len(cases),
        "n_classes": len(classes),
        "n_online_calls": n_online,
        "macro_f1": round(macro_f1, 4),
        "accuracy": round(accuracy, 4),
        "per_class": per_class,
        "predictions": predictions,
        "setup": ("Detector = tutor.analyze_test_submission (production path used by "
                  "/test/evaluate), real LLM chain with rate-limit pacing (even Groq "
                  "rotation + budget gate + checkpoint/resume). Ground truth frozen in "
                  "eval/fixtures/misconception_cases.json before any run."),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print(f"\n===== Metric 1: Misconception Detection =====")
    print(f"Accuracy: {accuracy:.1%}   Macro F1: {macro_f1:.1%}   "
          f"(N={len(cases)}, C={len(classes)}, online {n_online}/{len(predictions)})")
    for cls in classes:
        pc = per_class[cls]
        print(f"  {cls:8s} support={pc['support']} P={pc['precision']:.2f} "
              f"R={pc['recall']:.2f} F1={pc['f1']:.2f}")
    print(f"Results -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
