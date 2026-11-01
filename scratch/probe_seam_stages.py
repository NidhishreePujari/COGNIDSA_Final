"""Isolate the /session seam hang: run each stage with a timer."""
import sys, time
sys.path.insert(0, "src"); sys.path.insert(0, ".")

from test_engine import fallback_suite

suite = fallback_suite("recursion")
code = suite["reference_code"]
entry = suite["entry_function"] or "solve"
demo_args = (suite["cases"][0]["input"] if suite["cases"] else []) or []
call_args = ", ".join(repr(a) if not isinstance(a, str) else repr(a) for a in demo_args)
code = (
    code.rstrip()
    + f'\n\nprint("Input:", {call_args})\n'
    + f"result = {entry}({call_args})\n"
    + 'print("Result:", result)\n'
)
print("code tail:", code[-120:].replace("\n", "\\n"))

t0 = time.time()
from dsa_visualizer.tracer import trace_code
trace = trace_code(code)
print(f"trace_code: {time.time()-t0:.2f}s, steps={len(trace.get('steps', []))}, error={trace.get('error')}")

t1 = time.time()
from dsa_visualizer.classifier import classify_step_transitions
trace = classify_step_transitions(trace)
print(f"classify: {time.time()-t1:.2f}s")

t2 = time.time()
from dsa_visualizer.explainer import explain_steps
trace = explain_steps(trace, code, "Compute base raised to an integer exponent recursively.")
print(f"explain_steps: {time.time()-t2:.2f}s")

t3 = time.time()
from dsa_visualizer.nodes import build_visualization
html = build_visualization({"code": code, "problem": "power", "trace": trace})
print(f"build_visualization: {time.time()-t3:.2f}s, len={len(html)}")
print("ALL STAGES DONE")
