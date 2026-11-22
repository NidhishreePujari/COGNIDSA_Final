"""CogniDSA Phase 5 — Evidence Capture Logger Module.

Provides functions to record learner evidence events (code errors, quiz errors,
chat confusion, visualization hesitation) into an SQLite evidence_events table,
and updates the Cognitive Learner Model (CLM) based on recent evidence signals.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Optional

from clm_store import (
    DEFAULT_DB_PATH,
    get_learner_concept,
    normalize_concept,
    upsert_learner_concept
)
from misconception_math import (
    DEFAULT_DELTA,
    apply_delta,
    clamp_delta,
    normalize_scores,
    severity_magnitude,
)
from mss_engine import (
    compute_mss,
    normalize_signal,
    severity_band_hysteresis,
)


# Recency decay: evidence loses half its weight every 7 days, so an old
# failure cannot pin a learner at a high MSS band forever.
DECAY_HALF_LIFE_DAYS = 7.0


def decay_weight(
    timestamp: Optional[str],
    now: Optional[datetime] = None,
    half_life_days: float = DECAY_HALF_LIFE_DAYS,
) -> float:
    """Return a 0..1 recency weight for an evidence timestamp.

    Unknown/naive timestamps fall back to 1.0 (treat as fresh) so malformed
    rows can never silently disappear from the MSS.
    """
    if not timestamp:
        return 1.0
    try:
        ts = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return 1.0
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    age_days = max(0.0, (now - ts).total_seconds() / 86400.0)
    if half_life_days <= 0:
        return 1.0
    return float(0.5 ** (age_days / half_life_days))


def _raw_signal(evidence_type: str, raw_value: float) -> float:
    """Normalize one aggregate the same way ``compute_mss`` does.

    ``compute_mss`` treats a value in ``[0, 1]`` as an already-normalized
    signal and larger values as raw counts. Applying that rule BEFORE decay
    keeps the fresh-evidence result identical to the pre-decay behaviour while
    making the decay itself monotonic (decaying a normalized signal cannot
    flip it back into the "raw count" branch).
    """
    value = float(raw_value)
    if 0.0 <= value <= 1.0:
        return value
    return normalize_signal(evidence_type, value)


def init_evidence_db(db_path: str = DEFAULT_DB_PATH) -> None:
    """Initialize the evidence_events table in the shared SQLite database."""
    db_file = Path(db_path)
    if db_file.parent and str(db_file.parent) != ".":
        db_file.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS evidence_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                learner_id TEXT NOT NULL,
                concept TEXT NOT NULL,
                evidence_type TEXT NOT NULL,
                misconception_id TEXT,
                payload TEXT NOT NULL,
                is_resolved INTEGER DEFAULT 0,
                score_applied INTEGER DEFAULT 0,
                timestamp TIMESTAMP NOT NULL
            );
        """)
        # Migrate databases created before per-misconception strengths existed.
        cursor.execute("PRAGMA table_info(evidence_events)")
        columns = {row[1] for row in cursor.fetchall()}
        if "score_applied" not in columns:
            cursor.execute(
                "ALTER TABLE evidence_events ADD COLUMN score_applied INTEGER DEFAULT 0"
            )
        # Fold the legacy slash spelling so evidence and CLM rows agree on one
        # canonical concept key.
        cursor.execute(
            "UPDATE evidence_events SET concept = 'arrays_two_pointer' "
            "WHERE concept = 'arrays/two-pointer'"
        )
        conn.commit()


def _log_event(
    learner_id: str,
    concept: str,
    evidence_type: str,
    payload: dict[str, Any],
    misconception_id: Optional[str] = None,
    is_resolved: bool = False,
    score_applied: bool = False,
    timestamp: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH
) -> int:
    """Internal helper to write an evidence row to the evidence_events table."""
    init_evidence_db(db_path)
    concept = normalize_concept(concept)
    if not timestamp:
        timestamp = datetime.now(timezone.utc).isoformat()

    payload_json = json.dumps(payload)
    resolved_int = 1 if is_resolved else 0
    applied_int = 1 if score_applied else 0

    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO evidence_events (learner_id, concept, evidence_type, misconception_id, payload, is_resolved, score_applied, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (learner_id, concept, evidence_type, misconception_id, payload_json, resolved_int, applied_int, timestamp))
        conn.commit()
        row_id = cursor.lastrowid
    print(f"[evidence_logger] Logged event #{row_id}: type='{evidence_type}', learner='{learner_id}', concept='{concept}', misconception='{misconception_id}', resolved={is_resolved}", flush=True)
    return row_id


def log_code_error(
    learner_id: str,
    concept: str,
    misconception_id: str,
    error_signature: str,
    retry_count: int,
    execution_phase: str = "codegen_retry",
    timestamp: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH
) -> int:
    """Log code error evidence matching Phase 1 schema."""
    payload = {
        "evidence_type": "code_error",
        "learner_id": learner_id,
        "concept": concept,
        "misconception_id": misconception_id,
        "error_signature": error_signature,
        "retry_count": retry_count,
        "execution_phase": execution_phase,
        "timestamp": timestamp or datetime.now(timezone.utc).isoformat()
    }
    return _log_event(
        learner_id=learner_id,
        concept=concept,
        evidence_type="code_error",
        payload=payload,
        misconception_id=misconception_id,
        timestamp=timestamp,
        db_path=db_path
    )


def log_quiz_error(
    learner_id: str,
    concept: str,
    misconception_id: str,
    quiz_id: str,
    question_id: str,
    selected_option: str,
    correct_option: str,
    response_time_ms: int,
    severity: Optional[str] = None,
    severity_weight: Optional[float] = None,
    misconception_delta: Optional[int] = None,
    q_type: Optional[str] = None,
    passed: Optional[bool] = None,
    score_applied: bool = False,
    timestamp: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH
) -> int:
    """Log quiz error evidence matching Phase 1 schema.

    Extended for the theory-quiz feature: objective questions (mcq/msq) and
    LLM-judged interview answers may carry an LLM-guided strength change
    (``misconception_delta``) plus the severity the judge assigned. The delta
    is applied exactly once by :func:`update_clm_from_evidence` through the
    shared unapplied-evidence loop — the row must therefore stay
    ``score_applied=False`` (the default) until then.
    """
    payload = {
        "evidence_type": "quiz_error",
        "learner_id": learner_id,
        "concept": concept,
        "misconception_id": misconception_id,
        "quiz_id": quiz_id,
        "question_id": question_id,
        "selected_option": selected_option,
        "correct_option": correct_option,
        "response_time_ms": response_time_ms,
        "q_type": q_type,
        "passed": passed,
        "severity": severity,
        "severity_weight": severity_weight,
        "misconception_delta": misconception_delta,
        "timestamp": timestamp or datetime.now(timezone.utc).isoformat()
    }
    return _log_event(
        learner_id=learner_id,
        concept=concept,
        evidence_type="quiz_error",
        payload=payload,
        misconception_id=misconception_id,
        score_applied=score_applied,
        timestamp=timestamp,
        db_path=db_path
    )


def log_chat_confusion(
    learner_id: str,
    concept: str,
    message_id: str,
    user_prompt: str,
    confusion_category: str = "conceptual_gap",
    misconception_id: Optional[str] = None,
    severity: Optional[str] = None,
    severity_weight: Optional[float] = None,
    sentiment_score: float = -0.5,
    is_resolved: bool = False,
    step_index: Optional[int] = None,
    misconception_delta: Optional[int] = None,
    timestamp: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH
) -> int:
    """Log state-wise chat confusion evidence matching Phase 1 schema.

    ``misconception_delta`` is the LLM's requested strength change. It is
    clamped to a nonzero value in ``[-35, 35]``. Resolution decreases are
    applied by :func:`resolve_chat_confusions`, so resolved rows carry a delta
    of 0 and are marked as already applied.
    """
    effective_severity = severity or "medium"
    effective_weight = severity_weight if severity_weight is not None else 0.6
    if misconception_id and not is_resolved:
        score_delta = clamp_delta(
            misconception_delta,
            severity=effective_severity,
            severity_weight=effective_weight,
        )
    else:
        score_delta = 0

    payload = {
        "evidence_type": "chat_confusion",
        "learner_id": learner_id,
        "concept": concept,
        "misconception_id": misconception_id,
        "severity": effective_severity,
        "severity_weight": effective_weight,
        "message_id": message_id,
        "user_prompt": user_prompt,
        "confusion_category": confusion_category,
        "sentiment_score": sentiment_score,
        "step_index": step_index,
        "misconception_delta": score_delta,
        "timestamp": timestamp or datetime.now(timezone.utc).isoformat()
    }
    return _log_event(
        learner_id=learner_id,
        concept=concept,
        evidence_type="chat_confusion",
        payload=payload,
        misconception_id=misconception_id,
        is_resolved=is_resolved,
        score_applied=is_resolved,
        timestamp=timestamp,
        db_path=db_path
    )


def log_viz_hesitation(
    learner_id: str,
    concept: str,
    event_type: str,
    step_index: int,
    dwell_time_ms: int,
    misconception_id: Optional[str] = None,
    interaction_sequence: Optional[list[str]] = None,
    timestamp: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH
) -> int:
    """Log visualization hesitation evidence matching Phase 1 schema."""
    payload = {
        "evidence_type": "viz_hesitation",
        "learner_id": learner_id,
        "concept": concept,
        "misconception_id": misconception_id,
        "event_type": event_type,
        "step_index": step_index,
        "dwell_time_ms": dwell_time_ms,
        "interaction_sequence": interaction_sequence or [],
        "timestamp": timestamp or datetime.now(timezone.utc).isoformat()
    }
    return _log_event(
        learner_id=learner_id,
        concept=concept,
        evidence_type="viz_hesitation",
        payload=payload,
        misconception_id=misconception_id,
        timestamp=timestamp,
        db_path=db_path
    )


def log_test_result(
    learner_id: str,
    concept: str,
    suite_id: str,
    submission_number: int,
    all_passed: bool,
    failed_count: int,
    misconception_id: Optional[str] = None,
    severity: Optional[str] = None,
    severity_weight: Optional[float] = None,
    misconception_delta: Optional[int] = None,
    rationale: Optional[str] = None,
    score_applied: bool = False,
    problem_title: Optional[str] = None,
    timestamp: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH
) -> int:
    """Log a coding-test submission result.

    ``misconception_delta`` is the LLM-guided strength change already clamped
    to a signed value in ``[-35, 35]`` (negative = the test showed mastery and
    weakens the misconception, positive = the submission revealed it). The
    delta is applied exactly once by :func:`update_clm_from_evidence` through
    the shared unapplied-evidence path, unless ``score_applied`` is set (used
    for feedback-only submissions that must never move scores).
    """
    payload = {
        "evidence_type": "test_result",
        "learner_id": learner_id,
        "concept": concept,
        "suite_id": suite_id,
        "submission_number": submission_number,
        "all_passed": all_passed,
        "failed_count": failed_count,
        "misconception_id": misconception_id,
        "severity": severity or "none",
        "severity_weight": severity_weight if severity_weight is not None else (0.0 if all_passed else 0.6),
        "misconception_delta": misconception_delta,
        "rationale": rationale or "",
        "problem_title": problem_title,
        "timestamp": timestamp or datetime.now(timezone.utc).isoformat()
    }
    return _log_event(
        learner_id=learner_id,
        concept=concept,
        evidence_type="test_result",
        payload=payload,
        misconception_id=misconception_id,
        # NOTE: unlike chat rows, test rows always stay `is_resolved=False`.
        # The pending-delta loop skips resolved rows (that flag belongs to the
        # chat resolution flow), and test decreases must be applied there too.
        is_resolved=False,
        score_applied=score_applied,
        timestamp=timestamp,
        db_path=db_path
    )


def evaluate_hesitation_heuristic(
    event_type: str,
    dwell_time_ms: int,
    replay_count: int = 1,
    step_back_count: int = 1,
    pause_threshold_ms: int = 3000
) -> bool:
    """Evaluate whether an interaction pattern triggers hesitation logging heuristics.

    Heuristics:
    - Long Pause: Pause duration > pause_threshold_ms (default 3000ms / 3.0s).
    - Replay Spike: Replaying the visualization or step >= 2 times.
    - Step-back Loop: Stepping backward >= 2 consecutive times on a step.
    """
    if event_type == "pause" and dwell_time_ms >= pause_threshold_ms:
        return True
    if event_type == "replay" and replay_count >= 2:
        return True
    if event_type == "step_back" and step_back_count >= 2:
        return True
    return False


def set_chat_resolution(event_id: int, is_resolved: bool, db_path: str = DEFAULT_DB_PATH) -> None:
    """Update the resolution status of a logged chat confusion row."""
    init_evidence_db(db_path)
    resolved_int = 1 if is_resolved else 0
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE evidence_events SET is_resolved = ? WHERE id = ?", (resolved_int, event_id))
        conn.commit()


def _persist_scores(
    learner_id: str,
    concept: str,
    scores: dict[str, int],
    db_path: str = DEFAULT_DB_PATH
) -> dict[str, Any]:
    """Persist a misconception-strength mapping alongside the CLM record."""
    clean = normalize_scores(scores)
    record = get_learner_concept(learner_id, concept, db_path=db_path)
    upsert_learner_concept(
        learner_id=learner_id,
        concept=concept,
        mastery=record["mastery"] if record else 0.5,
        misconceptions=sorted(clean),
        severity=record["severity"] if record else "low",
        confidence=record["confidence"] if record else 0.5,
        misconception_scores=clean,
        db_path=db_path,
    )
    return clean


def resolve_chat_confusions(
    learner_id: str,
    concept: str,
    event_id: Optional[int] = None,
    delta: Optional[int] = None,
    misconception_id: Optional[str] = None,
    db_path: str = DEFAULT_DB_PATH
) -> int:
    """Mark unresolved chat-confusion evidence as resolved and weaken its score.

    Called when the learner signals that they now understand. If `event_id` is
    given only that row is resolved; otherwise every unresolved chat-confusion
    row for the learner+concept is resolved so the CLM can recover mastery.

    ``delta`` is the LLM's requested decrease (defaults to the maximum -35).
    It is clamped to a nonzero value in ``[-35, 0)``. The affected
    misconception's strength is reduced by that amount; if it reaches 0 the
    misconception is removed instead of being displayed as 0%.

    Returns the number of evidence rows updated.
    """
    init_evidence_db(db_path)
    concept = normalize_concept(concept)

    # Read the rows that are about to be resolved, so their pending detection
    # increases can be reflected before the resolution decrease is applied.
    with sqlite3.connect(db_path) as conn:
        if event_id is not None:
            rows = conn.execute(
                """
                SELECT id, misconception_id, payload, score_applied
                FROM evidence_events
                WHERE id = ? AND evidence_type = 'chat_confusion' AND is_resolved = 0
                """,
                (event_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, misconception_id, payload, score_applied
                FROM evidence_events
                WHERE learner_id = ? AND concept = ?
                  AND evidence_type = 'chat_confusion' AND is_resolved = 0
                """,
                (learner_id, concept),
            ).fetchall()

    record = get_learner_concept(learner_id, concept, db_path=db_path)
    scores = normalize_scores(record.get("misconception_scores") if record else {})

    affected: set[str] = set()
    for _row_id, mid, payload_json, applied in rows:
        if not mid:
            continue
        affected.add(mid)
        if applied:
            continue
        try:
            payload = json.loads(payload_json)
        except (TypeError, ValueError, json.JSONDecodeError):
            payload = {}
        change = clamp_delta(
            payload.get("misconception_delta"),
            severity=payload.get("severity"),
            severity_weight=payload.get("severity_weight"),
            direction=0,
        )
        scores = apply_delta(scores, mid, change)

    if misconception_id:
        affected.add(misconception_id)

    decrease = 0
    if affected:
        decrease = clamp_delta(-35 if delta is None else delta, direction=-1)
        for mid in affected:
            scores = apply_delta(scores, mid, decrease, direction=-1)
        _persist_scores(learner_id, concept, scores, db_path=db_path)

    with sqlite3.connect(db_path) as conn:
        if event_id is not None:
            cursor = conn.execute(
                """
                UPDATE evidence_events
                SET is_resolved = 1, score_applied = 1
                WHERE id = ? AND evidence_type = 'chat_confusion' AND is_resolved = 0
                """,
                (event_id,),
            )
        else:
            cursor = conn.execute(
                """
                UPDATE evidence_events
                SET is_resolved = 1, score_applied = 1
                WHERE learner_id = ? AND concept = ?
                  AND evidence_type = 'chat_confusion' AND is_resolved = 0
                """,
                (learner_id, concept),
            )
        conn.commit()
        updated = cursor.rowcount
    if updated:
        print(
            f"[evidence_logger] Resolved {updated} chat-confusion event(s) for "
            f"learner='{learner_id}', concept='{concept}', decrease={decrease}",
            flush=True
        )
    return updated


def get_recent_evidence(
    learner_id: str,
    concept: str,
    limit: int = 20,
    db_path: str = DEFAULT_DB_PATH
) -> list[dict[str, Any]]:
    """Retrieve recent evidence events for a learner and concept."""
    init_evidence_db(db_path)
    concept = normalize_concept(concept)
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, learner_id, concept, evidence_type, misconception_id, payload, is_resolved, timestamp, score_applied
            FROM evidence_events
            WHERE learner_id = ? AND concept = ?
            ORDER BY timestamp DESC
            LIMIT ?;
        """, (learner_id, concept, limit))
        rows = cursor.fetchall()

        events = []
        for r in rows:
            events.append({
                "id": r[0],
                "learner_id": r[1],
                "concept": r[2],
                "evidence_type": r[3],
                "misconception_id": r[4],
                "payload": json.loads(r[5]),
                "is_resolved": bool(r[6]),
                "timestamp": r[7],
                "score_applied": bool(r[8]),
            })
        return events


def get_unapplied_evidence(
    learner_id: str,
    concept: str,
    limit: int = 500,
    db_path: str = DEFAULT_DB_PATH
) -> list[dict[str, Any]]:
    """Return evidence rows whose misconception-strength delta has not been applied."""
    init_evidence_db(db_path)
    concept = normalize_concept(concept)
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, learner_id, concept, evidence_type, misconception_id, payload, is_resolved, timestamp, score_applied
            FROM evidence_events
            WHERE learner_id = ? AND concept = ? AND score_applied = 0
            ORDER BY id ASC
            LIMIT ?;
        """, (learner_id, concept, limit))
        rows = cursor.fetchall()

    events = []
    for r in rows:
        try:
            payload = json.loads(r[5])
        except (TypeError, ValueError, json.JSONDecodeError):
            payload = {}
        events.append({
            "id": r[0],
            "learner_id": r[1],
            "concept": r[2],
            "evidence_type": r[3],
            "misconception_id": r[4],
            "payload": payload,
            "is_resolved": bool(r[6]),
            "timestamp": r[7],
            "score_applied": bool(r[8]),
        })
    return events


def _mark_scores_applied(event_ids: list[int], db_path: str = DEFAULT_DB_PATH) -> None:
    """Flag evidence rows so their strength delta is never applied twice."""
    if not event_ids:
        return
    init_evidence_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "UPDATE evidence_events SET score_applied = 1 WHERE id = ?",
            [(event_id,) for event_id in event_ids],
        )
        conn.commit()


def update_clm_from_evidence(
    learner_id: str,
    concept: str,
    db_path: str = DEFAULT_DB_PATH
) -> Optional[dict[str, Any]]:
    """Pull recent evidence rows, compute new MSS & severity, and update CLM record."""
    concept = normalize_concept(concept)
    events = get_recent_evidence(learner_id, concept, limit=30, db_path=db_path)
    if not events:
        return get_learner_concept(learner_id, concept, db_path=db_path)

    code_errors = [e for e in events if e["evidence_type"] == "code_error"]
    quiz_errors = [e for e in events if e["evidence_type"] == "quiz_error"]
    chat_confusions = [e for e in events if e["evidence_type"] == "chat_confusion" and not e["is_resolved"]]
    viz_hesitations = [e for e in events if e["evidence_type"] == "viz_hesitation"]
    # A failed coding-test submission is semantically a quiz error: an
    # attempted synthesis check the learner could not pass.
    test_results = [e for e in events if e["evidence_type"] == "test_result"]
    failed_tests = [
        e for e in test_results
        if e["payload"].get("all_passed") is False
    ]

    # Retrieve current CLM state (scores) or start empty. Fetched before the
    # band so hysteresis can compare against the previous band.
    existing = get_learner_concept(learner_id, concept, db_path=db_path)

    # Recency-weighted signals: older evidence counts for less (half-life
    # DECAY_HALF_LIFE_DAYS), so the band can recover as the learner improves.
    # Each raw aggregate is normalized first, then multiplied by its decay
    # weight, so decay can never jump a value across compute_mss's
    # normalized/raw boundary.
    now = datetime.now(timezone.utc)
    code_signal = max(
        (
            _raw_signal("code_error", e["payload"].get("retry_count", 1))
            * decay_weight(e.get("timestamp"), now)
            for e in code_errors
        ),
        default=0.0,
    )
    quiz_signal = min(
        1.0,
        sum(
            _raw_signal("quiz_error", 1.0) * decay_weight(e.get("timestamp"), now)
            for e in quiz_errors + failed_tests
        ),
    )
    if chat_confusions:
        # A single unresolved confusion always registers (legacy 0.5 floor).
        total_weight = sum(
            float(e["payload"].get("severity_weight", 0.6)) for e in chat_confusions
        )
        chat_raw = max(0.5, total_weight)
        # Scale by the weight-weighted mean decay of the unresolved confusions.
        mean_decay = (
            sum(
                float(e["payload"].get("severity_weight", 0.6))
                * decay_weight(e.get("timestamp"), now)
                for e in chat_confusions
            )
            / total_weight
        ) if total_weight else 0.0
        chat_signal = min(1.0, _raw_signal("chat_confusion", chat_raw) * mean_decay)
    else:
        chat_signal = 0.0
    viz_signal = max(
        (
            _raw_signal("viz_hesitation", e["payload"].get("dwell_time_ms", 0))
            * decay_weight(e.get("timestamp"), now)
            for e in viz_hesitations
        ),
        default=0.0,
    )

    aggregated_evidence = {
        "code_error": float(code_signal),
        "quiz_error": float(quiz_signal),
        "chat_confusion": float(chat_signal),
        "viz_hesitation": float(viz_signal)
    }

    mss = compute_mss(aggregated_evidence)
    new_severity = severity_band_hysteresis(
        mss, existing["severity"] if existing else None
    )
    scores = normalize_scores(existing.get("misconception_scores")) if existing else {}
    current_mastery = existing["mastery"] if existing else 0.75

    # Apply each LLM-guided strength delta exactly once. A delta is clamped to
    # +/-35 by misconception_math; a zero delta is replaced by a severity-based
    # nonzero adjustment. Rows are flagged afterwards so retries cannot double
    # count an increase or decrease.
    pending = get_unapplied_evidence(learner_id, concept, db_path=db_path)
    applied_ids: list[int] = []
    has_new_evidence = False
    for event in pending:
        mid = event.get("misconception_id")
        payload = event.get("payload") or {}
        if mid and not event.get("is_resolved"):
            change = clamp_delta(
                payload.get("misconception_delta"),
                severity=payload.get("severity"),
                severity_weight=payload.get("severity_weight"),
                # Preserve the LLM's sign: a negative delta means the learner
                # showed understanding. A missing/zero delta falls back to a
                # positive severity-derived increase.
                direction=0,
            )
            if change > 0:
                has_new_evidence = True
            scores = apply_delta(scores, mid, change)
        applied_ids.append(event["id"])
    _mark_scores_applied(applied_ids, db_path=db_path)

    # Non-chat evidence (code errors, quiz errors, visualizer hesitation) has
    # no LLM delta. Give every unresolved misconception a starting strength so
    # the percentage is still meaningful and bounded.
    # quiz_error is also excluded: theory-quiz rows ALWAYS carry an explicit
    # LLM/deterministic delta, and a correct answer legitimately removes a
    # misconception — re-seeding it here would resurrect it from the dead.
    for e in events:
        if e["evidence_type"] in ("chat_confusion", "test_result", "quiz_error"):
            # Both carry explicit LLM deltas handled above (and a negative
            # delta can legitimately remove a misconception, which must not
            # be resurrected here), so never re-seed them.
            continue
        mid = e.get("misconception_id")
        if not mid or e.get("is_resolved") or mid in scores:
            continue
        payload = e.get("payload") or {}
        magnitude = severity_magnitude(
            payload.get("severity"),
            payload.get("severity_weight"),
        ) or DEFAULT_DELTA
        scores[mid] = magnitude

    misconceptions = sorted(scores)
    avg_score = (sum(scores.values()) / len(scores)) if scores else 0.0

    # Calculate average severity weight for active misconceptions
    active_weights = [
        float(e["payload"].get("severity_weight", 0.6))
        for e in events if e.get("misconception_id") and not e.get("is_resolved")
    ]
    avg_severity = (sum(active_weights) / len(active_weights)) if active_weights else 0.6

    # Adjust mastery deterministically from the current evidence/strength:
    # 1. Active misconceptions or errors pull mastery below the 0.75 baseline.
    #    Because the target is a pure function of the score, weakening a
    #    misconception raises mastery on the next update instead of penalising
    #    the learner repeatedly.
    if misconceptions or chat_confusions or code_errors or failed_tests:
        penalty = (
            0.06
            + (0.20 * mss)
            + (0.06 * len(misconceptions) * avg_severity)
            + (0.10 * (avg_score / 100.0))
        )
        target_mastery = max(0.05, 0.75 - penalty)
        if has_new_evidence:
            # A fresh misconception signal must visibly lower mastery, even if
            # the long-run target is above the learner's current value.
            new_mastery = max(0.05, min(current_mastery, target_mastery) - 0.05)
        elif current_mastery < target_mastery:
            # No new signal: a weakened misconception raises mastery, but only
            # in a controlled step rather than an abrupt jump.
            new_mastery = min(target_mastery, current_mastery + 0.10)
        else:
            new_mastery = max(target_mastery, current_mastery - 0.10)
    else:
        # 2. If misconceptions are clean / resolved and MSS is low, recover
        #    gradually towards the target.
        target_mastery = max(0.70, 1.0 - (0.5 * mss))
        if current_mastery < target_mastery:
            new_mastery = min(target_mastery, current_mastery + 0.10)
        else:
            new_mastery = min(0.98, current_mastery)

    new_mastery = round(min(0.98, max(0.05, new_mastery)), 4)

    # Confidence grows with observation volume, modulated by consistency
    confidence_gain = min(0.40, len(events) * 0.04)
    new_confidence = round(max(0.20, min(0.95, (0.50 + confidence_gain) * (1.0 - 0.15 * mss))), 4)

    upsert_learner_concept(
        learner_id=learner_id,
        concept=concept,
        mastery=new_mastery,
        misconceptions=misconceptions,
        severity=new_severity,
        confidence=new_confidence,
        misconception_scores=scores,
        db_path=db_path
    )

    updated = get_learner_concept(learner_id, concept, db_path=db_path)
    try:
        print(f"[evidence_logger] update_clm_from_evidence finished for learner='{learner_id}', concept='{concept}' -> mastery={new_mastery:.2f}, severity='{new_severity}', misconceptions={misconceptions}, scores={scores}", flush=True)
    except OSError:
        pass
    return updated
