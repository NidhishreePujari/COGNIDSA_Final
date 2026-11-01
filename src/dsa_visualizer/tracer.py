"""Execute generated Python code and capture a step-by-step execution trace.

We use Python's `sys.settrace` to visit every executed line, recording the
source line and the values of all local variables at that moment. That trace
is what the visualization node turns into an animated HTML panel.

This keeps things simple and *accurate*: instead of asking the LLM to guess
the trace, we actually run the code.
"""

import io
import sys
import traceback

# Safety valve: stop tracing after this many events so infinite loops can't
# hang the whole pipeline (this is the "brute force" protection).
MAX_TRACE_EVENTS = 1500

FAKE_FILENAME = "generated_code.py"


def _safe_value(value, limit: int = 160) -> str:
    """Turn a Python value into a short, JSON-friendly string."""
    try:
        if isinstance(value, bool) or value is None:
            return repr(value)
        if isinstance(value, (int, float, str)):
            return repr(value)
        if isinstance(value, (list, tuple, dict, set)):
            return repr(value)[:limit]
        # Show an object's attributes so things like linked-list nodes render
        # meaningfully (e.g. {'val': 1, 'next': <object>}).
        if hasattr(value, "__dict__"):
            return repr(vars(value))[:limit]
        return f"<{type(value).__name__}>"
    except Exception:
        return "<unserializable>"


def _snapshot_variables(frame) -> dict:
    """Snapshot local variables of a frame as simple strings."""
    snapshot = {}
    for name, value in frame.f_locals.items():
        if name.startswith("__"):
            continue
        snapshot[name] = _safe_value(value)
    return snapshot


class _TraceCollector:
    """Small class that holds the list of captured steps."""

    def __init__(self, source_lines):
        self.source_lines = source_lines
        self.steps = []
        self.event_count = 0
        self.errors = []

    def source_for(self, lineno: int) -> str:
        if 1 <= lineno <= len(self.source_lines):
            return self.source_lines[lineno - 1].rstrip()
        return ""

    def trace_func(self, frame, event, arg):
        # Only watch the code we generated ourselves.
        if frame.f_code.co_filename != FAKE_FILENAME:
            return self.trace_func

        self.event_count += 1
        if self.event_count > MAX_TRACE_EVENTS:
            raise RuntimeError(
                "Trace step limit exceeded (possible infinite loop). "
                "Please generate simpler code."
            )

        if event == "line":
            self.steps.append(
                {
                    "step": len(self.steps) + 1,
                    "event": "line",
                    "line": frame.f_lineno,
                    "code": self.source_for(frame.f_lineno),
                    "variables": _snapshot_variables(frame),
                }
            )
        elif event == "return":
            self.steps.append(
                {
                    "step": len(self.steps) + 1,
                    "event": "return",
                    "line": frame.f_lineno,
                    "code": self.source_for(frame.f_lineno),
                    "variables": _snapshot_variables(frame),
                }
            )
        return self.trace_func


def trace_code(code: str) -> dict:
    """Compile + run `code`, returning a dict with steps, output and errors.

    Returns: {
        "ok": bool,
        "steps": [ {step, event, line, code, variables}, ... ],
        "output": str,          # anything printed by the program
        "error": str | None     # runtime error message, if any
    }
    """
    result = {"ok": True, "steps": [], "output": "", "error": None}

    # Map line numbers to source text.
    source_lines = code.splitlines()
    collector = _TraceCollector(source_lines)

    try:
        compiled = compile(code, FAKE_FILENAME, "exec")
    except SyntaxError as exc:
        result.update(ok=False, error=f"SyntaxError: {exc}")
        return result

    namespace = {"__name__": "__main__"}
    stdout_capture = io.StringIO()

    previous_trace = sys.gettrace()
    sys.settrace(collector.trace_func)

    # Redirect stdout so we can capture what the program prints.
    real_stdout = sys.stdout
    sys.stdout = stdout_capture
    try:
        exec(compiled, namespace)
    except SystemExit:
        pass
    except Exception as exc:
        result["ok"] = False
        result["error"] = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
    finally:
        sys.stdout = real_stdout
        sys.settrace(previous_trace)

    result["steps"] = collector.steps
    result["output"] = stdout_capture.getvalue()

    # If we hit the step limit, exec itself raised -> error is captured above.
    return result
