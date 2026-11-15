"""Metric 10 — Trace Accuracy.

Runs each frozen program through the production tracer
(dsa_visualizer.tracer.trace_code) and checks the hand-verified golden
milestones: a milestone matches when SOME trace step shows the same variable
states (compared through the tracer's own _safe_value formatting) and the
step's code line contains the milestone's code fragment.

Line numbers are deliberately NOT compared.

Result = matched milestones / total. Written to
eval/results/metric10_trace.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from dsa_visualizer.tracer import trace_code, _safe_value  # noqa: E402
from fixtures_trace_golden import PROGRAMS  # noqa: E402

OUT = ROOT / "eval" / "results" / "metric10_trace.json"


def main() -> int:
    print(f"Tracing {len(PROGRAMS)} frozen programs...")
    rows = []
    total = matched = 0
    for prog in PROGRAMS:
        trace = trace_code(prog["code"])
        steps = trace.get("steps", [])
        ok = trace.get("ok", False)
        row = {"id": prog["id"], "title": prog["title"],
               "trace_ok": bool(ok), "n_steps": len(steps),
               "error": (trace.get("errors") or [""])[0] if not ok else "",
               "milestones": []}
        for ms in prog["milestones"]:
            want = {k: _safe_value(v) for k, v in ms["variables"].items()}
            found = None
            for st in steps:
                got = st.get("variables", {})
                if ms["code_contains"] in (st.get("code") or "") and \
                        all(got.get(k) == v for k, v in want.items()):
                    found = st.get("step")
                    break
            total += 1
            hit = found is not None
            matched += hit
            row["milestones"].append({
                "description": ms["description"],
                "matched": hit,
                "at_step": found,
            })
            print(f"  {'OK ' if hit else 'MISS'} {prog['id']}: {ms['description']}")
        rows.append(row)

    result = {
        "metric": "Trace Accuracy",
        "n_programs": len(PROGRAMS),
        "n_milestones": total,
        "matched": matched,
        "result": f"{matched}/{total}",
        "rate": round(matched / total, 4) if total else 0.0,
        "rows": rows,
        "setup": ("Tracer = dsa_visualizer.tracer.trace_code (production path). "
                  "Milestones hand-verified BEFORE any run and compared as "
                  "variable states, never line numbers."),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\n===== Metric 10: Trace Accuracy =====")
    print(f"Result: {matched}/{total} milestones = {matched / total:.1%}")
    print(f"Results -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
