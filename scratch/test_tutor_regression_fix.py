"""Demonstration and verification script for Tutor Regression Fix."""

import json
import os
import sys
from pathlib import Path
import sqlite3
import tempfile

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from clm_store import init_db, get_learner_concept, upsert_learner_concept
from fastapi.testclient import TestClient
from server import app

client = TestClient(app)

def run_regression_test():
    print("=" * 70)
    print("COGNIDSA TUTOR CHAT REGRESSION VERIFICATION")
    print("=" * 70)

    temp_dir = tempfile.mkdtemp()
    db_path = str(Path(temp_dir) / "test_tutor_reg.db")
    init_db(db_path)
    os.environ["COGNIDSA_DB_PATH"] = db_path

    learner_id = "test_user_remove_dups"
    concept = "arrays_two_pointer"

    upsert_learner_concept(
        learner_id=learner_id,
        concept=concept,
        mastery=0.80,
        misconceptions=[],
        severity="low",
        confidence=0.85,
        db_path=db_path
    )

    print(f"\n[1] Initial State for Learner '{learner_id}':")
    init_clm = get_learner_concept(learner_id, concept, db_path=db_path)
    print(f"  Mastery: {init_clm['mastery']*100:.1f}%, Severity: {init_clm['severity']}, Misconceptions: {init_clm['misconceptions']}")

    # Exact question from the user's prompt
    user_question = "why parameter 'nums' is passed in removeDuplicates?"

    payload = {
        "learner_id": learner_id,
        "concept": concept,
        "problem": "Remove Duplicates from Sorted Array",
        "user_prompt": user_question,
        "step_index": 0,
        "code_line": "def removeDuplicates(nums):",
        "variables": {"nums": [1, 1, 2, 2, 3]},
        "explanation": "Function definition and parameter initialization",
        "full_code": "def removeDuplicates(nums):\n    if not nums: return 0\n    i = 0\n    for j in range(1, len(nums)):\n        if nums[j] != nums[i]:\n            i += 1\n            nums[i] = nums[j]\n    return i + 1"
    }

    print(f"\n[2] Submitting Question to Help Chat:")
    print(f"  Prompt: \"{user_question}\"")

    response = client.post("/chat/ask", json=payload)
    assert response.status_code == 200
    data = response.json()

    tutor_reply = data.get("reply", "")
    misconception_id = data.get("misconception_id")
    clm_state = data.get("clm_state")

    print(f"\n[3] Tutor Chat Bubble Output (User-Facing):")
    # Clean non-ascii for cp1252 terminal printing
    clean_reply = tutor_reply.encode('ascii', 'replace').decode('ascii')
    print(f"  --------------------------------------------------")
    print(f"  {clean_reply}")
    print(f"  --------------------------------------------------")

    # Assertions for Deliverable 1 & 2
    assert tutor_reply, "Tutor response must not be empty"
    assert "User Safety:" not in tutor_reply, "Tutor response must not contain safety strings"
    assert "safe" != tutor_reply.strip().lower(), "Tutor response must not be the word 'safe'"
    assert "ARR-" not in tutor_reply and "REC-" not in tutor_reply and "SORT-" not in tutor_reply, "Tutor response must not leak taxonomy IDs"
    assert len(tutor_reply) > 25, "Tutor response must be a full explanatory sentence"
    print("\n  [PASS] Verified: Chat bubble contains ONLY real natural-language explanation!")

    # Verify Background Evidence & CLM Persistence in clm.db
    print(f"\n[4] Background CLM & Evidence Persistence in clm.db:")
    with sqlite3.connect(db_path) as conn:
        c = conn.cursor()
        c.execute("SELECT id, evidence_type, misconception_id, payload FROM evidence_events WHERE learner_id = ?", (learner_id,))
        ev_rows = c.fetchall()
        print(f"  Evidence Events Table ({len(ev_rows)} logged):")
        for row in ev_rows:
            p = json.loads(row[3])
            print(f"    - Event #{row[0]}: type={row[1]}, misconception={row[2]}, prompt=\"{p.get('user_prompt')}\"")

        c.execute("SELECT mastery, misconceptions, severity FROM clm_state WHERE learner_id = ? AND concept = ?", (learner_id, concept))
        stored_clm = c.fetchone()
        print(f"  CLM State Table:")
        print(f"    - Mastery: {stored_clm[0]*100:.1f}%")
        print(f"    - Severity: {stored_clm[2].upper()}")
        print(f"    - Misconceptions: {stored_clm[1]}")

        assert len(ev_rows) >= 1
        assert stored_clm is not None

    print("\n" + "=" * 70)
    print("ALL REGRESSION CHECKS PASSED: REAL ANSWERS + BACKGROUND EVIDENCE")
    print("=" * 70)

if __name__ == "__main__":
    run_regression_test()
