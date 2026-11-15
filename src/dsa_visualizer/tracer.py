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
import types

# Safety valve: stop tracing after this many events so infinite loops can't
# hang the whole pipeline (this is the "brute force" protection).
MAX_TRACE_EVENTS = 1500

FAKE_FILENAME = "generated_code.py"

# How many linked-list nodes to render in one chain before truncating.
MAX_CHAIN_NODES = 24


def _safe_value(value, limit: int = 160, depth: int = 2) -> str:
    """Turn a Python value into a short, JSON-friendly string.

    Formatting rules (learner-friendly, no giant dumps):
    * primitives -> repr;
    * collections -> formatted item-by-item with a depth budget so nested
      object instances never explode into ``<__main__.X object at 0x…>``;
    * classes, functions and modules -> a compact ``<class X>`` /
      ``<function x>`` tag (never the raw ``mappingproxy`` of a class);
    * linked-list style nodes (``val`` + ``next``) -> a readable chain
      like ``5 → 6 → 4 → None``.
    """
    try:
        if value is None or isinstance(value, bool):
            return repr(value)
        if isinstance(value, (int, float)):
            return repr(value)
        if isinstance(value, str):
            s = repr(value)
            return s if len(s) <= limit else s[:limit] + "…"
        if isinstance(value, (list, tuple, set, frozenset)):
            if depth <= 0:
                return f"<{type(value).__name__} of length {len(value)}>"
            items = list(value)
            open_c, close_c = ("(", ")") if isinstance(value, tuple) else (
                ("[", "]") if isinstance(value, list) else ("{", "}")
            )
            body = ", ".join(
                _safe_value(v, max(limit // 2, 40), depth - 1) for v in items[:12]
            )
            more = f", …(+{len(items) - 12})" if len(items) > 12 else ""
            s = f"{open_c}{body}{more}{close_c}"
            return s if len(s) <= limit else s[:limit] + "…"
        if isinstance(value, dict):
            if depth <= 0:
                return f"<dict of length {len(value)}>"
            body = ", ".join(
                f"{_safe_value(k, 40, depth - 1)}: {_safe_value(v, max(limit // 2, 40), depth - 1)}"
                for k, v in list(value.items())[:12]
            )
            more = f", …(+{len(value) - 12})" if len(value) > 12 else ""
            s = "{" + body + more + "}"
            return s if len(s) <= limit else s[:limit] + "…"
        if isinstance(value, types.ModuleType):
            return f"<module {getattr(value, '__name__', '?')}>"
        if isinstance(value, type):
            return f"<class {getattr(value, '__name__', '?')}>"
        if callable(value):
            return f"<function {getattr(value, '__name__', '?')}>"
        # A linked-list style chain renders as "5 → 6 → 4 → None" instead of
        # a pile of object addresses (cycles guarded by visited-id set).
        if hasattr(value, "val") and hasattr(value, "next"):
            chain = _linked_chain(value)
            if chain is not None:
                return chain if len(chain) <= limit else chain[:limit] + "…"
        if depth > 0 and hasattr(value, "__dict__"):
            attrs = vars(value)
            if attrs and not isinstance(attrs, types.MappingProxyType):
                body = ", ".join(
                    f"{k}: {_safe_value(v, max(limit // 2, 40), depth - 1)}"
                    for k, v in list(attrs.items())[:8]
                )
                s = f"{type(value).__name__}({body})"
                return s if len(s) <= limit else s[:limit] + "…"
            if not attrs:
                return f"<{type(value).__name__}>"
        return f"<{type(value).__name__}>"
    except Exception:
        return "<unserializable>"


def _linked_chain(node) -> "str | None":
    """Render a val/next chain like ``5 → 6 → 4 → None``.

    Returns ``None`` if the object does not actually behave like a linked-list
    node chain, so the caller can fall through to generic formatting.
    """
    parts: list[str] = []
    visited: set[int] = set()
    count = 0
    current = node
    while current is not None:
        obj_id = id(current)
        if obj_id in visited:
            parts.append("…(cycle)")
            break
        visited.add(obj_id)
        if count >= MAX_CHAIN_NODES:
            parts.append(f"…(+{MAX_CHAIN_NODES} shown)")
            break
        try:
            val = current.val
            nxt = current.next
        except Exception:
            return None
        if isinstance(val, str):
            parts.append(repr(val))
        elif isinstance(val, (int, float, bool)) or val is None:
            parts.append(repr(val) if isinstance(val, bool) else str(val))
        else:
            parts.append(_safe_value(val, 60, 1))
        count += 1
        current = nxt
    if count == 0:
        return None
    parts.append("None")
    return " → ".join(parts)


def _snapshot_variables(frame) -> dict:
    """Snapshot the meaningful local variables of a frame as simple strings.

    Skips noise that is never a *state* the learner reasons about:
    dunder names, classes, functions, modules — so a module-level
    ``def add_two_numbers(...)`` step shows the data variables, not
    ``mappingproxy({...})`` dumps of the class object.
    """
    snapshot = {}
    for name, value in frame.f_locals.items():
        if name.startswith("__"):
            continue
        if isinstance(value, (type, types.ModuleType)):
            continue
        if callable(value) and not (hasattr(value, "val") and hasattr(value, "next")):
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
