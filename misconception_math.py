"""Pure math for per-misconception strength percentages.

Each active misconception carries a strength between 1 and 100. A single
LLM-guided adjustment may move that strength by at most 35 points in either
direction. The math is deliberately side-effect free so it can be unit tested
and reused by the evidence logger, the FastAPI server and the classifier.

Rules
-----
* strength never leaves the inclusive range 1..100 while the misconception is
  active;
* a single increase or decrease is capped at 35 points;
* a delta of exactly 0 is never accepted -- a severity-derived magnitude is
  substituted instead;
* if a decrease would take the strength to 0 (or below), the misconception is
  removed rather than shown as "0%".
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

MIN_SCORE = 1
MAX_SCORE = 100
MAX_DELTA = 35
DEFAULT_DELTA = 20

# Severity band -> magnitude of one adjustment. The strongest band uses the
# full legal delta; weaker bands move the percentage less.
SEVERITY_MAGNITUDE = {
    "none": 0,
    "very_low": 7,
    "low": 14,
    "medium": 21,
    "high": 28,
    "very_high": 35,
}


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def severity_magnitude(
    severity: Optional[str] = None,
    severity_weight: Optional[float] = None,
) -> int:
    """Map a severity band/weight to a positive adjustment magnitude (0..35)."""
    key = (severity or "").strip().lower()
    if key in SEVERITY_MAGNITUDE and SEVERITY_MAGNITUDE[key] > 0:
        return SEVERITY_MAGNITUDE[key]

    weight = _as_float(severity_weight, 0.0)
    if weight <= 0:
        return 0
    weight = max(0.0, min(1.0, weight))
    return max(1, min(MAX_DELTA, int(round(weight * MAX_DELTA))))


def clamp_delta(
    delta: Any,
    *,
    severity: Optional[str] = None,
    severity_weight: Optional[float] = None,
    direction: int = 0,
) -> int:
    """Return a legal, nonzero signed delta in ``[-35, 35]``.

    ``direction`` may be ``1`` (force an increase), ``-1`` (force a decrease),
    or ``0`` (keep the sign supplied by the caller/LLM). When the supplied
    delta is missing or zero, a severity-derived magnitude is used.
    """
    try:
        value = int(round(_as_float(delta, 0.0)))
    except (TypeError, ValueError):
        value = 0

    if value == 0:
        magnitude = severity_magnitude(severity, severity_weight) or DEFAULT_DELTA
        sign = -1 if direction < 0 else 1
        value = sign * magnitude

    if direction > 0:
        value = abs(value)
    elif direction < 0:
        value = -abs(value)

    value = max(-MAX_DELTA, min(MAX_DELTA, value))
    if value == 0:  # defensive: a zero delta is never legal
        value = -1 if direction < 0 else 1
    return value


def normalize_scores(scores: Optional[Mapping[str, Any]]) -> dict[str, int]:
    """Coerce a score mapping into clean ``{id: 1..100}`` entries."""
    if not isinstance(scores, Mapping):
        return {}
    clean: dict[str, int] = {}
    for key, raw in scores.items():
        if not isinstance(key, str) or not key.strip():
            continue
        try:
            value = int(round(_as_float(raw, 0.0)))
        except (TypeError, ValueError):
            continue
        if value <= 0:
            continue
        clean[key.strip()] = max(MIN_SCORE, min(MAX_SCORE, value))
    return clean


def apply_delta(
    scores: Optional[Mapping[str, Any]],
    misconception_id: Optional[str],
    delta: Any,
    *,
    severity: Optional[str] = None,
    severity_weight: Optional[float] = None,
    direction: int = 0,
) -> dict[str, int]:
    """Return a new score mapping with one legal adjustment applied.

    A misconception whose strength falls to 0 is removed from the mapping so a
    "0%" misconception can never be displayed.
    """
    result = normalize_scores(scores)
    if not misconception_id or not str(misconception_id).strip():
        return result

    mid = str(misconception_id).strip()
    change = clamp_delta(
        delta,
        severity=severity,
        severity_weight=severity_weight,
        direction=direction,
    )
    current = result.get(mid, 0)
    updated = max(0, min(MAX_SCORE, current + change))
    if updated <= 0:
        result.pop(mid, None)
    else:
        result[mid] = updated
    return result


def strongest(scores: Optional[Mapping[str, Any]]) -> tuple[Optional[str], int]:
    """Return the misconception with the highest strength and its percentage."""
    clean = normalize_scores(scores)
    if not clean:
        return None, 0
    mid = max(clean, key=lambda key: clean[key])
    return mid, clean[mid]
