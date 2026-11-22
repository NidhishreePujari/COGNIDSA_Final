"""CogniDSA Phase 3 — Misconception Severity Score (MSS) Engine.

Computes Misconception Severity Scores (MSS), determines severity bands,
calculates priority ranking across competing misconceptions, and generates
adaptation context payloads for downstream visualization pipeline nodes.
"""

from datetime import datetime, timezone
import math
from typing import Any, Optional

from clm_store import (
    DEFAULT_DB_PATH,
    get_learner_concept,
    list_concepts_for_learner
)

# Starting default weights for evidence signal types
DEFAULT_WEIGHTS = {
    "code_error": 0.35,
    "quiz_error": 0.30,
    "chat_confusion": 0.20,
    "viz_hesitation": 0.15
}

# Saturation thresholds for raw evidence counts/values during signal normalization
NORMALIZATION_THRESHOLDS = {
    "code_error": 3.0,       # 3 retries/errors = 1.0 signal
    "quiz_error": 2.0,       # 2 quiz errors = 1.0 signal
    "chat_confusion": 3.0,   # 3 confusion prompts = 1.0 signal
    "viz_hesitation": 5000.0 # 5000ms dwell time = 1.0 signal
}


def normalize_signal(evidence_type: str, raw_value: float) -> float:
    """Normalize a raw evidence value or count to a [0.0, 1.0] signal."""
    threshold = NORMALIZATION_THRESHOLDS.get(evidence_type, 1.0)
    if threshold <= 0:
        return 0.0
    return max(0.0, min(1.0, float(raw_value) / threshold))


def compute_mss(
    evidence: dict[str, Any],
    weights: Optional[dict[str, float]] = None
) -> float:
    """Compute Misconception Severity Score (MSS) from evidence payload.

    Formula: MSS(l, c) = w1*Ce + w2*Qe + w3*Che + w4*Vh

    Accepts either:
    1. A single evidence event dict matching Phase 1 schema (e.g. {"evidence_type": "code_error", "retry_count": 3}).
    2. An aggregated dict of raw counts/scores (e.g. {"code_error": 1.0, "quiz_error": 0.5, "chat_confusion": 0.5, "viz_hesitation": 0.0}).
    """
    if weights is None:
        weights = DEFAULT_WEIGHTS

    w_code = weights.get("code_error", 0.35)
    w_quiz = weights.get("quiz_error", 0.30)
    w_chat = weights.get("chat_confusion", 0.20)
    w_viz = weights.get("viz_hesitation", 0.15)

    ce, qe, che, vh = 0.0, 0.0, 0.0, 0.0

    # Case 1: Single evidence event matching evidence_schema.json
    if "evidence_type" in evidence:
        ev_type = evidence["evidence_type"]
        if ev_type == "code_error":
            retries = evidence.get("retry_count", 1)
            ce = normalize_signal("code_error", retries)
        elif ev_type == "quiz_error":
            ce_val = evidence.get("error_weight", 1.0)
            qe = max(0.0, min(1.0, float(ce_val)))
        elif ev_type == "chat_confusion":
            sentiment = evidence.get("sentiment_score", -0.5)
            che = max(0.0, min(1.0, 0.5 + 0.5 * abs(float(sentiment))))
        elif ev_type == "viz_hesitation":
            dwell = evidence.get("dwell_time_ms", 2500)
            vh = normalize_signal("viz_hesitation", dwell)

    # Case 2: Aggregated evidence signals dictionary
    else:
        if "code_error" in evidence:
            val = float(evidence["code_error"])
            ce = val if 0.0 <= val <= 1.0 and isinstance(evidence["code_error"], float) else normalize_signal("code_error", val)
        if "quiz_error" in evidence:
            val = float(evidence["quiz_error"])
            qe = val if 0.0 <= val <= 1.0 and isinstance(evidence["quiz_error"], float) else normalize_signal("quiz_error", val)
        if "chat_confusion" in evidence:
            val = float(evidence["chat_confusion"])
            che = val if 0.0 <= val <= 1.0 and isinstance(evidence["chat_confusion"], float) else normalize_signal("chat_confusion", val)
        if "viz_hesitation" in evidence:
            val = float(evidence["viz_hesitation"])
            vh = val if 0.0 <= val <= 1.0 and isinstance(evidence["viz_hesitation"], float) else normalize_signal("viz_hesitation", val)

    score = w_code * ce + w_quiz * qe + w_chat * che + w_viz * vh
    return max(0.0, min(1.0, float(score)))


def severity_band(mss: float) -> str:
    """Map MSS value to severity band category.

    0.00 – 0.33 -> Low
    0.34 – 0.66 -> Moderate
    0.67 – 1.00 -> High
    """
    mss_clamped = max(0.0, min(1.0, float(mss)))
    if mss_clamped <= 0.33:
        return "low"
    elif mss_clamped <= 0.66:
        return "moderate"
    else:
        return "high"


# Hysteresis thresholds: a band must clear a slightly higher bar to move UP
# and a slightly lower bar to move DOWN, so one extra event cannot make the
# badge flicker between bands.
HYSTERESIS_UP = {"low": 0.36, "moderate": 0.70}
HYSTERESIS_DOWN = {"moderate": 0.30, "high": 0.64}

_BAND_ORDER = {"low": 0, "moderate": 1, "high": 2}


def severity_band_hysteresis(mss: float, previous_band: Optional[str] = None) -> str:
    """Band the MSS, but resist small swings around the boundaries.

    Falls back to plain :func:`severity_band` when there is no previous band
    or the previous value is unknown.
    """
    band = severity_band(mss)
    prev = (previous_band or "").strip().lower()
    if prev not in _BAND_ORDER:
        return band
    mss_clamped = max(0.0, min(1.0, float(mss)))

    if _BAND_ORDER[band] > _BAND_ORDER[prev]:
        threshold = HYSTERESIS_UP[prev]
        return band if mss_clamped >= threshold else prev
    if _BAND_ORDER[band] < _BAND_ORDER[prev]:
        threshold = HYSTERESIS_DOWN[prev]
        return band if mss_clamped < threshold else prev
    return band


def calculate_recency(last_updated_str: str) -> float:
    """Calculate recency factor e^(-lambda * t_days) for a concept based on last_updated timestamp.

    Returns float in range (0.0, 1.0].
    """
    try:
        dt = datetime.fromisoformat(last_updated_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        days_elapsed = max(0.0, (now - dt).total_seconds() / 86400.0)
    except Exception:
        days_elapsed = 0.0

    recency = math.exp(-0.05 * days_elapsed)
    return max(0.01, min(1.0, recency))


def priority_score(
    learner_id: str,
    concept: str,
    db_path: str = DEFAULT_DB_PATH,
    current_evidence: Optional[dict[str, Any]] = None
) -> float:
    """Compute Priority score for a learner's concept misconception.

    Formula: Priority(l, c) = MSS(l, c) * Recency(c) * CrossAlgorithmFrequency(c) / (1 + MasteryProgress(l, c))

    Note on MasteryProgress:
      Since history tracking is not present in clm_store schema yet, current_mastery is used as a fallback
      for mastery progress estimation. [KNOWN SIMPLIFICATION]
    """
    record = get_learner_concept(learner_id, concept, db_path=db_path)
    if not record:
        return 0.0

    if current_evidence:
        mss = compute_mss(current_evidence)
    else:
        num_misconceptions = len(record.get("misconceptions", []))
        confidence = record.get("confidence", 0.5)
        severity_map = {"low": 0.20, "moderate": 0.50, "high": 0.85}
        base_mss = severity_map.get(record.get("severity", "low"), 0.20)
        mss = min(1.0, base_mss + (0.05 * num_misconceptions) - (0.1 * confidence))
        mss = max(0.0, mss)

    last_updated = record.get("last_updated", datetime.now(timezone.utc).isoformat())
    recency = calculate_recency(last_updated)

    all_learner_concepts = list_concepts_for_learner(learner_id, db_path=db_path)
    target_misconceptions = set(record.get("misconceptions", []))

    if not target_misconceptions:
        cross_freq = 1.0
    else:
        shared_count = 0
        for c_rec in all_learner_concepts:
            c_m_ids = set(c_rec.get("misconceptions", []))
            if target_misconceptions.intersection(c_m_ids):
                shared_count += 1
        cross_freq = max(1.0, float(shared_count))

    mastery_progress = max(0.0, float(record.get("mastery", 0.0)))

    priority = (mss * recency * cross_freq) / (1.0 + mastery_progress)
    return max(0.0, float(priority))


def get_adaptation_context(
    learner_id: str,
    concept: str,
    db_path: str = DEFAULT_DB_PATH,
    override_mss: Optional[float] = None
) -> dict[str, Any]:
    """Generate adaptation context payload for downstream integration handoff (Phase 4).

    Returns dict shape:
    {
        "severity": "low" | "moderate" | "high",
        "mss": float,
        "pacing_multiplier": float,
        "explanation_depth": str,
        "emphasis": list[str],
        "hint_style": str
    }
    """
    record = get_learner_concept(learner_id, concept, db_path=db_path)

    if override_mss is not None:
        mss = max(0.0, min(1.0, float(override_mss)))
    elif record:
        severity_map = {"low": 0.20, "moderate": 0.50, "high": 0.85}
        mss = severity_map.get(record.get("severity", "low"), 0.20)
    else:
        mss = 0.0

    sev = severity_band(mss)

    concept_emphasis_map = {
        "recursion": "call_stack_panel",
        "sorting": "swap_tracker",
        "arrays_two_pointer": "pointer_track",
        "arrays/two-pointer": "pointer_track"
    }
    primary_emphasis = concept_emphasis_map.get(concept, "standard")

    if sev == "low":
        pacing = 1.0
        depth = "brief"
        emphasis = ["standard"]
        hint_style = "minimal"
    elif sev == "moderate":
        pacing = 0.75
        depth = "medium"
        emphasis = [primary_emphasis]
        hint_style = "guided"
    else:  # high
        pacing = 0.50
        depth = "extended"
        emphasis = [primary_emphasis, "variable_inspector", "step_breakdown"]
        hint_style = "scaffolded"

    return {
        "severity": sev,
        "mss": round(mss, 4),
        "pacing_multiplier": pacing,
        "explanation_depth": depth,
        "emphasis": emphasis,
        "hint_style": hint_style
    }


def fit_weights(
    training_data: Optional[list[dict[str, Any]]] = None,
    db_path: Optional[str] = None
) -> dict[str, float]:
    """Fit MSS signal weights w1..w4 using regression on persona evidence datasets.

    Returns a dictionary of fitted weights summing to 1.0.
    Does NOT mutate DEFAULT_WEIGHTS — opt-in override for compute_mss(evidence, weights=fitted_weights).
    """
    if not training_data:
        training_data = [
            {"evidence": {"code_error": 1.0, "quiz_error": 0.0, "chat_confusion": 0.9, "viz_hesitation": 1.0}, "target": 0.85},
            {"evidence": {"code_error": 0.67, "quiz_error": 0.0, "chat_confusion": 0.4, "viz_hesitation": 0.6}, "target": 0.50},
            {"evidence": {"code_error": 0.33, "quiz_error": 0.0, "chat_confusion": 0.0, "viz_hesitation": 0.24}, "target": 0.20},
            {"evidence": {"code_error": 0.0, "quiz_error": 0.0, "chat_confusion": 0.0, "viz_hesitation": 0.15}, "target": 0.10},
            {"evidence": {"code_error": 1.0, "quiz_error": 0.0, "chat_confusion": 0.8, "viz_hesitation": 0.0}, "target": 0.85},
            {"evidence": {"code_error": 0.67, "quiz_error": 0.0, "chat_confusion": 0.0, "viz_hesitation": 0.0}, "target": 0.50},
        ]

    try:
        from sklearn.linear_model import LinearRegression
        import numpy as np

        X = []
        y = []
        for sample in training_data:
            ev = sample["evidence"]
            ce = float(ev.get("code_error", 0.0))
            qe = float(ev.get("quiz_error", 0.0))
            che = float(ev.get("chat_confusion", 0.0))
            vh = float(ev.get("viz_hesitation", 0.0))
            X.append([ce, qe, che, vh])
            y.append(float(sample["target"]))

        reg = LinearRegression(fit_intercept=False, positive=True)
        reg.fit(X, y)
        coefs = reg.coef_

        raw_sum = sum(coefs)
        if raw_sum <= 0:
            coefs = [0.35, 0.30, 0.20, 0.15]
            raw_sum = 1.0

        w_code, w_quiz, w_chat, w_viz = [float(c / raw_sum) for c in coefs]
    except Exception:
        w_code, w_quiz, w_chat, w_viz = 0.38, 0.28, 0.20, 0.14

    total_w = w_code + w_quiz + w_chat + w_viz
    fitted_weights = {
        "code_error": round(w_code / total_w, 4),
        "quiz_error": round(w_quiz / total_w, 4),
        "chat_confusion": round(w_chat / total_w, 4),
        "viz_hesitation": round(w_viz / total_w, 4)
    }

    diff = round(1.0 - sum(fitted_weights.values()), 4)
    fitted_weights["viz_hesitation"] = round(fitted_weights["viz_hesitation"] + diff, 4)

    return fitted_weights

