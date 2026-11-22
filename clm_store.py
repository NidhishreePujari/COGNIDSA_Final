"""Cognitive Learner Model (CLM) Storage Module.

Provides SQLite-backed storage for learner concept mastery, misconceptions,
severity, and confidence levels as defined in CogniDSA Phase 1 taxonomy & schema.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
from typing import Any, Callable, Optional

from misconception_math import normalize_scores

DEFAULT_DB_PATH = "clm.db"

VALID_CONCEPTS = {
    "recursion",
    "sorting",
    "arrays_two_pointer"
}

VALID_SEVERITIES = {"low", "moderate", "high"}


# Legacy/alternate spellings that should not crash the pipeline: they are
# folded onto the canonical concept the UI's dropdown uses. The slash form is
# an ALIAS only (never a second valid key) so one learner cannot accumulate
# two rows of mastery/misconceptions for the same concept.
_CONCEPT_ALIASES = {
    "arrays": "arrays_two_pointer",
    "array": "arrays_two_pointer",
    "two-pointer": "arrays_two_pointer",
    "two pointer": "arrays_two_pointer",
    "arrays/two-pointer": "arrays_two_pointer",
    "arrays / two-pointer": "arrays_two_pointer",
}


def normalize_concept(concept: str) -> str:
    """Map legacy/alias concept spellings onto a valid concept key.

    Unknown concepts are returned unchanged (the caller validates), so this
    never invents a concept the rest of the system does not know.
    """
    if not isinstance(concept, str):
        return concept
    key = concept.strip().lower()
    if key in _CONCEPT_ALIASES:
        return _CONCEPT_ALIASES[key]
    # Exact case-insensitive match onto a known concept ("Recursion" -> "recursion")
    for valid in VALID_CONCEPTS:
        if valid.lower() == key:
            return valid
    return concept.strip()


def canonical_concept(concept: str) -> str:
    """Normalize and validate a concept key in one step.

    Raises ``ValueError`` for anything that is not one of the supported
    concepts, so API callers can turn it into a 400 instead of silently
    writing CLM/evidence rows under an unknown key.
    """
    key = normalize_concept(concept)
    if key not in VALID_CONCEPTS:
        raise ValueError(
            f"Unknown concept '{concept}'. Allowed: {', '.join(sorted(VALID_CONCEPTS))}."
        )
    return key


def get_taxonomy_misconceptions(taxonomy_path: Path | str = "taxonomy.md") -> set[str]:
    """Parse taxonomy.md to extract valid misconception IDs, with static fallback."""
    fallback_ids = {
        "REC-01", "REC-02", "REC-03", "REC-04", "REC-05",
        "SORT-01", "SORT-02", "SORT-03", "SORT-04", "SORT-05",
        "ARR-01", "ARR-02", "ARR-03", "ARR-04", "ARR-05",
        # COMP-01 (complexity overestimation) is part of the canonical taxonomy
        # used by the classifier/prompts even though taxonomy.md does not list it.
        "COMP-01"
    }
    path = Path(taxonomy_path)
    if not path.exists():
        return fallback_ids

    try:
        content = path.read_text(encoding="utf-8")
        matches = re.findall(r"(REC-\d{2}|SORT-\d{2}|ARR-\d{2}|COMP-\d{2})", content)
        if matches:
            return set(matches) | {"COMP-01"}
    except Exception:
        pass
    return fallback_ids


def init_db(db_path: str = DEFAULT_DB_PATH) -> None:
    """Initialize SQLite database table for CLM if it does not exist."""
    db_file = Path(db_path)
    if db_file.parent and str(db_file.parent) != ".":
        db_file.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clm_state (
                learner_id TEXT NOT NULL,
                concept TEXT NOT NULL,
                mastery REAL NOT NULL,
                misconceptions TEXT NOT NULL,
                severity TEXT NOT NULL,
                confidence REAL NOT NULL,
                misconception_scores TEXT NOT NULL DEFAULT '{}',
                last_updated TIMESTAMP NOT NULL,
                PRIMARY KEY (learner_id, concept)
            );
        """)
        # Migrate databases created before per-misconception strengths existed.
        cursor.execute("PRAGMA table_info(clm_state)")
        columns = {row[1] for row in cursor.fetchall()}
        if "misconception_scores" not in columns:
            cursor.execute(
                "ALTER TABLE clm_state ADD COLUMN misconception_scores TEXT NOT NULL DEFAULT '{}'"
            )
            # Backfill a sensible starting strength for misconceptions that
            # were recorded before the percentage column existed.
            cursor.execute("SELECT learner_id, concept, misconceptions FROM clm_state")
            for learner_id, concept, misconceptions_json in cursor.fetchall():
                try:
                    miscs = json.loads(misconceptions_json)
                except (TypeError, ValueError):
                    miscs = []
                scores = {
                    m.strip(): 35
                    for m in miscs
                    if isinstance(m, str) and m.strip()
                }
                if scores:
                    cursor.execute(
                        "UPDATE clm_state SET misconception_scores = ? WHERE learner_id = ? AND concept = ?",
                        (json.dumps(scores, sort_keys=True), learner_id, concept),
                    )
        _migrate_legacy_concept_keys(cursor)
        conn.commit()


def _migrate_legacy_concept_keys(cursor) -> None:
    """Fold the legacy ``arrays/two-pointer`` rows onto the canonical key.

    Older builds stored the slash spelling as its own concept, so the same
    learner could hold two CLM rows for one concept (split mastery, split
    misconception scores). Collisions are merged deterministically:
    misconception sets are unioned, strengths take the max, and the row with
    the newer ``last_updated`` supplies mastery/severity/confidence.
    """
    legacy, canonical = "arrays/two-pointer", "arrays_two_pointer"
    cursor.execute(
        "SELECT learner_id, mastery, misconceptions, severity, confidence, "
        "misconception_scores, last_updated FROM clm_state WHERE concept = ?",
        (legacy,),
    )
    for learner_id, mastery, misc_json, severity, confidence, scores_json, updated in cursor.fetchall():
        cursor.execute(
            "SELECT mastery, misconceptions, severity, confidence, "
            "misconception_scores, last_updated FROM clm_state "
            "WHERE learner_id = ? AND concept = ?",
            (learner_id, canonical),
        )
        existing = cursor.fetchone()
        if existing is None:
            cursor.execute(
                "UPDATE clm_state SET concept = ? WHERE learner_id = ? AND concept = ?",
                (canonical, learner_id, legacy),
            )
            continue

        try:
            legacy_miscs = json.loads(misc_json) or []
        except (TypeError, ValueError):
            legacy_miscs = []
        try:
            canonical_miscs = json.loads(existing[1]) or []
        except (TypeError, ValueError):
            canonical_miscs = []
        try:
            legacy_scores = json.loads(scores_json) or {}
        except (TypeError, ValueError):
            legacy_scores = {}
        try:
            canonical_scores = json.loads(existing[4]) or {}
        except (TypeError, ValueError):
            canonical_scores = {}

        merged_scores = normalize_scores(canonical_scores)
        for key, value in normalize_scores(legacy_scores).items():
            merged_scores[key] = max(merged_scores.get(key, 0), value)
        merged_miscs = sorted({m for m in list(canonical_miscs) + list(legacy_miscs) if m})

        # ISO-8601 UTC timestamps sort lexicographically; take the newer row's
        # scalar state.
        if str(updated) > str(existing[5]):
            keep_mastery, keep_sev, keep_conf, keep_updated = (
                mastery, severity, confidence, updated,
            )
        else:
            keep_mastery, keep_sev, keep_conf, keep_updated = (
                existing[0], existing[2], existing[3], existing[5],
            )

        cursor.execute(
            "DELETE FROM clm_state WHERE learner_id = ? AND concept = ?",
            (learner_id, legacy),
        )
        cursor.execute(
            "UPDATE clm_state SET mastery = ?, misconceptions = ?, severity = ?, "
            "confidence = ?, misconception_scores = ?, last_updated = ? "
            "WHERE learner_id = ? AND concept = ?",
            (
                keep_mastery,
                json.dumps(merged_miscs),
                keep_sev,
                keep_conf,
                json.dumps(merged_scores, sort_keys=True),
                keep_updated,
                learner_id,
                canonical,
            ),
        )


def _validate_inputs(
    learner_id: str,
    concept: str,
    mastery: float,
    misconceptions: list[str],
    severity: str,
    confidence: float,
    misconception_scores: Optional[dict[str, int]] = None,
) -> None:
    """Validate CLM field values against schema and taxonomy rules."""
    if not isinstance(learner_id, str) or not learner_id.strip():
        raise ValueError("learner_id must be a non-empty string.")

    concept = normalize_concept(concept)
    if concept not in VALID_CONCEPTS:
        raise ValueError(f"Invalid concept '{concept}'. Allowed: {sorted(list(VALID_CONCEPTS))}")

    if not (isinstance(mastery, (int, float)) and 0.0 <= mastery <= 1.0):
        raise ValueError(f"mastery must be a float between 0.0 and 1.0 (got {mastery}).")

    if not (isinstance(confidence, (int, float)) and 0.0 <= confidence <= 1.0):
        raise ValueError(f"confidence must be a float between 0.0 and 1.0 (got {confidence}).")

    if severity not in VALID_SEVERITIES:
        raise ValueError(f"Invalid severity '{severity}'. Allowed: {sorted(list(VALID_SEVERITIES))}")

    if not isinstance(misconceptions, list):
        raise ValueError("misconceptions must be a list of strings.")

    valid_ids = get_taxonomy_misconceptions()
    for m_id in misconceptions:
        if not isinstance(m_id, str) or not m_id.strip():
            raise ValueError("Every misconception in misconceptions must be a non-empty string.")
        # If formatted as a structured taxonomy code (e.g. UNKNOWN-99, REC-99), validate against taxonomy
        if re.match(r"^[A-Z]+-\d+$", m_id.strip()) and m_id.strip() not in valid_ids:
            raise ValueError(f"Unknown or invalid misconception_id '{m_id}'. Must be in Phase 1 taxonomy.")

    if misconception_scores is not None:
        if not isinstance(misconception_scores, dict):
            raise ValueError("misconception_scores must be a dict mapping misconception IDs to 0-100.")
        for key, value in misconception_scores.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError("Every key in misconception_scores must be a non-empty string.")
            if not isinstance(value, (int, float)) or not (0 <= value <= 100):
                raise ValueError(
                    f"misconception_scores['{key}'] must be a number between 0 and 100 (got {value})."
                )


def upsert_learner_concept(
    learner_id: str,
    concept: str,
    mastery: float,
    misconceptions: list[str],
    severity: str,
    confidence: float,
    misconception_scores: Optional[dict[str, int]] = None,
    db_path: str = DEFAULT_DB_PATH
) -> None:
    """Insert or update a learner's concept state in the CLM store.

    ``misconception_scores`` maps each active misconception to its strength
    percentage (1-100). When omitted, any existing scores are preserved; new
    rows start with an empty mapping.

    Legacy/alias concept spellings (e.g. "arrays") are normalized to the
    canonical key BEFORE validation and the write, so a stray alias from a
    viz/evidence payload cannot crash the pipeline with a 500 — and the
    stored row always uses one canonical concept key.
    """
    concept = normalize_concept(concept)
    _validate_inputs(
        learner_id,
        concept,
        mastery,
        misconceptions,
        severity,
        confidence,
        misconception_scores,
    )
    init_db(db_path)

    now_iso = datetime.now(timezone.utc).isoformat()
    misconceptions_json = json.dumps(misconceptions)

    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        if misconception_scores is None:
            if not misconceptions:
                # Clearing the active list must also clear stale strengths.
                scores = {}
            else:
                cursor.execute(
                    "SELECT misconception_scores FROM clm_state WHERE learner_id = ? AND concept = ?;",
                    (learner_id, concept),
                )
                existing = cursor.fetchone()
                try:
                    scores = normalize_scores(json.loads(existing[0])) if existing and existing[0] else {}
                except (TypeError, ValueError, json.JSONDecodeError):
                    scores = {}
                # Never keep a strength for a misconception that is no longer
                # present in the active list.
                active = {m.strip() for m in misconceptions if isinstance(m, str)}
                scores = {key: value for key, value in scores.items() if key in active}
        else:
            scores = normalize_scores(misconception_scores)
        scores_json = json.dumps(scores, sort_keys=True)

        cursor.execute("""
            INSERT INTO clm_state (learner_id, concept, mastery, misconceptions, severity, confidence, misconception_scores, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(learner_id, concept) DO UPDATE SET
                mastery = excluded.mastery,
                misconceptions = excluded.misconceptions,
                severity = excluded.severity,
                confidence = excluded.confidence,
                misconception_scores = excluded.misconception_scores,
                last_updated = excluded.last_updated;
        """, (learner_id, concept, float(mastery), misconceptions_json, severity, float(confidence), scores_json, now_iso))
    try:
        print(f"[clm_store] Saved CLM state for learner='{learner_id}', concept='{concept}': mastery={float(mastery):.2f}, severity='{severity}', misconceptions={misconceptions}, scores={scores}", flush=True)
    except OSError:
        pass


def get_learner_concept(
    learner_id: str,
    concept: str,
    db_path: str = DEFAULT_DB_PATH
) -> Optional[dict[str, Any]]:
    """Retrieve concept state record for a given learner and concept."""
    init_db(db_path)
    concept = normalize_concept(concept)
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT learner_id, concept, mastery, misconceptions, severity, confidence, last_updated, misconception_scores
            FROM clm_state
            WHERE learner_id = ? AND concept = ?;
        """, (learner_id, concept))
        row = cursor.fetchone()
        if not row:
            return None

        try:
            scores = normalize_scores(json.loads(row[7])) if row[7] else {}
        except (TypeError, ValueError, json.JSONDecodeError):
            scores = {}

        return {
            "learner_id": row[0],
            "concept": row[1],
            "mastery": row[2],
            "misconceptions": json.loads(row[3]),
            "severity": row[4],
            "confidence": row[5],
            "last_updated": row[6],
            "misconception_scores": scores,
        }


def list_concepts_for_learner(
    learner_id: str,
    db_path: str = DEFAULT_DB_PATH
) -> list[dict[str, Any]]:
    """List all concept state records stored for a given learner."""
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT learner_id, concept, mastery, misconceptions, severity, confidence, last_updated, misconception_scores
            FROM clm_state
            WHERE learner_id = ?
            ORDER BY concept ASC;
        """, (learner_id,))
        rows = cursor.fetchall()
        result = []
        for r in rows:
            try:
                scores = normalize_scores(json.loads(r[7])) if r[7] else {}
            except (TypeError, ValueError, json.JSONDecodeError):
                scores = {}
            result.append({
                "learner_id": r[0],
                "concept": r[1],
                "mastery": r[2],
                "misconceptions": json.loads(r[3]),
                "severity": r[4],
                "confidence": r[5],
                "last_updated": r[6],
                "misconception_scores": scores,
            })
        return result


def default_linear_decay(
    mastery: float,
    confidence: float,
    elapsed_seconds: float,
    decay_rate_per_day: float = 0.05
) -> tuple[float, float]:
    """Default linear decay function reducing confidence and mastery based on time elapsed."""
    days_elapsed = max(0.0, elapsed_seconds) / 86400.0
    decay_amount = days_elapsed * decay_rate_per_day

    new_confidence = max(0.0, confidence - decay_amount)
    new_mastery = max(0.0, mastery - (decay_amount * 0.5))
    return new_mastery, new_confidence


def apply_decay(
    learner_id: str,
    concept: str,
    decay_fn: Optional[Callable[[float, float, float], tuple[float, float]]] = None,
    db_path: str = DEFAULT_DB_PATH
) -> None:
    """Apply time decay to a learner's concept record using an injectable decay function."""
    record = get_learner_concept(learner_id, concept, db_path=db_path)
    if not record:
        return

    if decay_fn is None:
        decay_fn = default_linear_decay

    last_updated_dt = datetime.fromisoformat(record["last_updated"])
    now_dt = datetime.now(timezone.utc)

    if last_updated_dt.tzinfo is None:
        last_updated_dt = last_updated_dt.replace(tzinfo=timezone.utc)

    elapsed_seconds = (now_dt - last_updated_dt).total_seconds()
    if elapsed_seconds < 0:
        elapsed_seconds = 0.0

    current_mastery = record["mastery"]
    current_confidence = record["confidence"]

    new_mastery, new_confidence = decay_fn(current_mastery, current_confidence, elapsed_seconds)

    new_mastery = max(0.0, min(1.0, float(new_mastery)))
    new_confidence = max(0.0, min(1.0, float(new_confidence)))

    upsert_learner_concept(
        learner_id=learner_id,
        concept=concept,
        mastery=new_mastery,
        misconceptions=record["misconceptions"],
        severity=record["severity"],
        confidence=new_confidence,
        misconception_scores=record.get("misconception_scores"),
        db_path=db_path
    )


def list_all_learners(db_path: str = DEFAULT_DB_PATH) -> list[str]:
    """List all distinct learner_ids present in the CLM database."""
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT learner_id FROM clm_state ORDER BY learner_id ASC;")
        rows = cursor.fetchall()
        return [r[0] for r in rows if r[0]]

