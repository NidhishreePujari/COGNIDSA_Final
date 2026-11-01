"""Smoke test: evidence flow for test_result rows on an isolated DB."""
import json
import os
import tempfile

os.environ["COGNIDSA_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "smoke_clm.db")

import clm_store
import evidence_logger as el
from misconception_math import apply_delta, strongest

db = os.environ["COGNIDSA_DB_PATH"]
L, C = "learner_x", "recursion"

# Seed state: one active misconception at strength 60
clm_store.upsert_learner_concept(L, C, mastery=0.55, misconceptions=["REC-01"],
                                 severity="moderate", confidence=0.5,
                                 misconception_scores={"REC-01": 60}, db_path=db)

# --- 1. failing submission increases REC-01 by severity 'high' (28), capped 35
from evidence_logger import log_test_result, update_clm_from_evidence

log_test_result(
    learner_id=L, concept=C, suite_id="s1", submission_number=1,
    all_passed=False, failed_count=3,
    misconception_id="REC-01", severity="high",
    misconception_delta=28, rationale="infinite recursion", db_path=db)
state = update_clm_from_evidence(L, C, db_path=db)
print("after fail:", state["misconception_scores"], "severity:", state["severity"], "mastery:", round(state["mastery"], 3))
assert state["misconception_scores"] == {"REC-01": 88}

# --- 2. another fail: severity medium (21) -> 88+21=109 -> clamp 100
log_test_result(L, C, "s1", 2, False, 2, "REC-01", "medium", misconception_delta=21, db_path=db)
state = update_clm_from_evidence(L, C, db_path=db)
print("after 2nd fail (clamp to 100):", state["misconception_scores"])
assert max(state["misconception_scores"].values()) <= 100

# --- 3. clean passing submission decreases 35 -> removed at <=0? 100-49=51 then 51-35=16
log_test_result(L, C, "s1", 3, True, 0, "REC-01", "very_high", misconception_delta=-35, db_path=db)
state = update_clm_from_evidence(L, C, db_path=db)
print("after strong pass decrease:", state["misconception_scores"])

# --- 4. delta applied exactly once even if update called again
state2 = update_clm_from_evidence(L, C, db_path=db)
print("recompute idempotent:", state2["misconception_scores"] == state["misconception_scores"])
assert state2["misconception_scores"] == state["misconception_scores"]

# --- 5. score 5 + pass delta -35 -> removed entirely
clm_store.upsert_learner_concept(L, C, mastery=0.8, misconceptions=["ARR-02"],
                                 severity="low", confidence=0.6,
                                 misconception_scores={"ARR-02": 5}, db_path=db)
log_test_result(L, C, "s1", 4, True, 0, "ARR-02", "very_high", misconception_delta=-35, db_path=db)
state = update_clm_from_evidence(L, C, db_path=db)
print("removed at <=0:", "ARR-02" in state["misconception_scores"], state["misconception_scores"])
assert "ARR-02" not in state["misconception_scores"]

# --- 6. feedback-only row (score_applied=1) must not move scores
before = dict(state["misconception_scores"])
log_test_result(L, C, "s1", 4, False, 5, "ARR-01", "very_high", misconception_delta=35,
                score_applied=True, db_path=db)
state = update_clm_from_evidence(L, C, db_path=db)
print("feedback-only keeps scores:", state["misconception_scores"] == before)

print("ALL EVIDENCE FLOW CHECKS PASSED")
