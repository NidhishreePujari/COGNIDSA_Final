"""Catch where explain_steps actually hangs: faulthandler dumps the stack."""
import faulthandler, sys, time
sys.path.insert(0, "src"); sys.path.insert(0, ".")

from test_engine import fallback_suite
from dsa_visualizer.tracer import trace_code
from dsa_visualizer.classifier import classify_step_transitions

suite = fallback_suite("recursion")
code = suite["reference_code"]
code = code.rstrip() + '\n\nprint("Input:", 2, 10)\nresult = power(2, 10)\nprint("Result:", result)\n'
trace = classify_step_transitions(trace_code(code))

faulthandler.dump_traceback_later(45, exit=True)
t = time.time()
from dsa_visualizer.explainer import explain_steps
trace = explain_steps(trace, code, "power recursively")
print(f"explain_steps: {time.time()-t:.2f}s")
print("DONE")
