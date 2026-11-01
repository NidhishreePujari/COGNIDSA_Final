"""Pure-Python animation-type classifier.

Runs *between* the trace node and the visualization node. It diffs each pair of
consecutive trace steps (the local-variable snapshots the tracer captured) and
tags every step with an ``animation_type`` plus any extra data the front-end
needs (e.g. the two swapped indices). No LLM is involved; this is plain Python.

Animation types produced:
    swap        two indices of the same array exchanged values
    pointer_move  a scalar/pointer variable changed value
    allocate      a new variable name appeared in locals
    append        an array grew by one element
    pop           an array shrank by one element
    dict_update   a dict gained / lost / changed a key
    highlight     fallback - just highlight the executed line
"""


def _split_outer(text: str, delim: str = ","):
    """Split `text` on `delim`, ignoring delimiters inside quotes or brackets."""
    parts = []
    current = []
    quote = None
    depth = 0
    for ch in text:
        if quote:
            current.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "'\"":
            quote = ch
            current.append(ch)
        elif ch in "[{(":
            depth += 1
            current.append(ch)
        elif ch in "]})":
            depth -= 1
            current.append(ch)
        elif ch == delim and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    parts.append("".join(current).strip())
    return parts


def _parse_list(value: str):
    """Best-effort parse of a Python repr'd list into its element strings."""
    s = value.strip()
    if len(s) < 2 or s[0] != "[" or s[-1] != "]":
        return None
    inner = s[1:-1]
    if not inner.strip():
        return []
    return _split_outer(inner)


def _parse_dict(value: str):
    """Best-effort parse of a Python repr'd dict into (key, value) pairs."""
    s = value.strip()
    if len(s) < 2 or s[0] != "{" or s[-1] != "}":
        return None
    inner = s[1:-1]
    if not inner.strip():
        return []
    pairs = []
    for part in _split_outer(inner):
        colon = part.find(":")
        if colon == -1:
            return None
        pairs.append((part[:colon].strip(), part[colon + 1 :].strip()))
    return pairs


def _classify_value_change(name: str, old: str, new: str):
    """Classify a single variable whose repr changed between two steps.

    Returns (animation_type, priority, info_dict) or None.
    Priority is used to pick the most structural change when a step contains
    several simultaneous variable updates.
    """
    old_list = _parse_list(old)
    new_list = _parse_list(new)

    if old_list is not None and new_list is not None:
        if len(old_list) == len(new_list):
            diffs = [k for k in range(len(old_list)) if old_list[k] != new_list[k]]
            # Exact two-position exchange -> a swap.
            if (
                len(diffs) == 2
                and old_list[diffs[0]] == new_list[diffs[1]]
                and old_list[diffs[1]] == new_list[diffs[0]]
            ):
                return ("swap", 6, {"array": name, "indices": diffs})
            return ("highlight", 1, {})
        # Grew by exactly one element appended at the end.
        if len(new_list) == len(old_list) + 1 and old_list == new_list[:-1]:
            return (
                "append",
                5,
                {"array": name, "index": len(new_list) - 1, "value": new_list[-1]},
            )
        # Shrank by exactly one element removed from the end.
        if len(new_list) == len(old_list) - 1 and new_list == old_list[:-1]:
            return (
                "pop",
                5,
                {"array": name, "index": len(old_list) - 1, "value": old_list[-1]},
            )
        return ("highlight", 1, {})

    old_dict = _parse_dict(old)
    new_dict = _parse_dict(new)
    if old_dict is not None and new_dict is not None:
        old_map = dict(old_dict)
        new_map = dict(new_dict)
        added = set(new_map) - set(old_map)
        removed = set(old_map) - set(new_map)
        if added:
            return ("dict_update", 4, {"dict_var": name, "key": sorted(added)[0], "action": "add"})
        if removed:
            return ("dict_update", 4, {"dict_var": name, "key": sorted(removed)[0], "action": "remove"})
        changed = [k for k in set(new_map) & set(old_map) if new_map[k] != old_map[k]]
        if changed:
            return ("dict_update", 4, {"dict_var": name, "key": changed[0], "action": "change"})
        return ("highlight", 1, {})

    # Scalar / pointer variable whose value changed.
    if old != new:
        return (
            "pointer_move",
            2,
            {"variable": name, "old_value": old, "new_value": new},
        )
    return None


def _classify_transition(prev_vars: dict, cur_vars: dict):
    """Classify the change between two variable snapshots."""
    candidates = []
    for name in sorted(set(prev_vars) | set(cur_vars)):
        if name not in prev_vars:
            candidates.append(("allocate", 3, {"variable": name}))
        elif name not in cur_vars:
            candidates.append(
                ("pointer_move", 2, {"variable": name, "old_value": prev_vars[name], "new_value": None})
            )
        elif prev_vars[name] != cur_vars[name]:
            result = _classify_value_change(name, prev_vars[name], cur_vars[name])
            if result:
                candidates.append(result)

    if not candidates:
        return "highlight", {}
    # Pick the most structural change that happened in this step.
    candidates.sort(key=lambda c: c[1], reverse=True)
    return candidates[0][0], candidates[0][2]


def classify_step_transitions(trace: dict) -> dict:
    """Add an ``animation_type`` (plus extras) to every step of the trace.

    The input trace (from the tracer) is returned unchanged in structure;
    each step merely gains new fields. The first step has no predecessor, so it
    is always ``highlight``.
    """
    steps = trace.get("steps", [])
    classified = []
    prev_vars: dict = {}

    for index, step in enumerate(steps):
        new_step = dict(step)
        if index == 0:
            new_step["animation_type"] = "highlight"
        else:
            anim_type, info = _classify_transition(prev_vars, step.get("variables", {}))
            new_step["animation_type"] = anim_type
            new_step.update(info)
        classified.append(new_step)
        prev_vars = step.get("variables", {})

    out = dict(trace)
    out["steps"] = classified
    return out
