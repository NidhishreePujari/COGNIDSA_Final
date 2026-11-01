"""Mastery recovery: resolving a misconception must raise mastery again."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evidence_logger import (
    get_recent_evidence,
    log_chat_confusion,
    resolve_chat_confusions,
    update_clm_from_evidence,
)


def _seed_confusion(db_path: str) -> None:
    log_chat_confusion(
        learner_id="learner-1",
        concept="recursion",
        message_id="msg-1",
        user_prompt="I don't understand why the base case returns 1.",
        confusion_category="conceptual_gap",
        misconception_id="REC-01",
        severity="high",
        severity_weight=0.9,
        sentiment_score=-0.8,
        is_resolved=False,
        step_index=1,
        db_path=db_path,
    )


def test_unresolved_confusion_lowers_mastery(tmp_path):
    db = str(tmp_path / "clm.db")
    _seed_confusion(db)
    state = update_clm_from_evidence("learner-1", "recursion", db_path=db)
    assert state is not None
    assert state["mastery"] < 0.75
    assert "REC-01" in state["misconceptions"]


def test_resolving_raises_mastery_and_clears_misconception(tmp_path):
    db = str(tmp_path / "clm.db")
    _seed_confusion(db)
    low = update_clm_from_evidence("learner-1", "recursion", db_path=db)
    assert low is not None

    updated = resolve_chat_confusions("learner-1", "recursion", db_path=db)
    assert updated == 1

    high = update_clm_from_evidence("learner-1", "recursion", db_path=db)
    assert high is not None
    assert high["mastery"] > low["mastery"]
    assert high["misconceptions"] == []

    # Resolving again is a no-op (idempotent).
    assert resolve_chat_confusions("learner-1", "recursion", db_path=db) == 0


def test_resolve_single_event_by_id(tmp_path):
    db = str(tmp_path / "clm.db")
    _seed_confusion(db)
    assert update_clm_from_evidence("learner-1", "recursion", db_path=db) is not None

    row = get_recent_evidence("learner-1", "recursion", db_path=db)[0]
    assert row["misconception_id"] == "REC-01"
    assert row["is_resolved"] is False

    assert resolve_chat_confusions("learner-1", "recursion", event_id=row["id"], db_path=db) == 1
    refreshed = get_recent_evidence("learner-1", "recursion", db_path=db)[0]
    assert refreshed["is_resolved"] is True
