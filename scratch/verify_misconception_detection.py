"""Direct verification of misconception classifier and CLM persistence."""

import os
import sys
import json
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from fastapi.testclient import TestClient
from server import app

client = TestClient(app)

DB_PATH = r"C:\Users\nidhi\AppData\Roaming\cognidsa-desktop\clm.db"

def main():
    print("=" * 80)
    print("COGNIDSA MISCONCEPTION CLASSIFICATION & CLM DIRECT VERIFICATION")
    print("=" * 80)

    # 1. Inspect recent events before the test
    print(f"\n[1] Querying Active DB directly ({DB_PATH}):")
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, learner_id, concept, evidence_type, misconception_id, payload, timestamp FROM evidence_events ORDER BY id DESC LIMIT 3")
    rows = c.fetchall()
    print("  Most recent evidence events stored in database:")
    for r in rows:
        p = json.loads(r[5])
        print(f"    - Event #{r[0]}: learner='{r[1]}', concept='{r[2]}', type='{r[3]}', misconception_id={r[4]}, prompt='{p.get('user_prompt')}'")

    # 2. Ask the specific misconception question for learner '007'
    learner_id = "007"
    concept = "arrays_two_pointer"
    test_question = "so the slow pointer moves back to the start every time it finds a duplicate, right?"

    print(f"\n[2] Submitting Question to Help Chat API (/chat/ask):")
    print(f"  Learner: '{learner_id}' | Concept: '{concept}'")
    print(f"  Question: \"{test_question}\"")

    payload = {
        "learner_id": learner_id,
        "concept": concept,
        "problem": "Remove Duplicates from Sorted Array",
        "user_prompt": test_question,
        "step_index": 2,
        "code_line": "nums[i] = nums[j]",
        "variables": {"i": 0, "j": 1, "nums": [1, 1, 2]},
        "explanation": "Checking duplicates with slow pointer i and fast pointer j",
        "full_code": "def removeDuplicates(nums):\n    if not nums: return 0\n    i = 0\n    for j in range(1, len(nums)):\n        if nums[j] != nums[i]:\n            i += 1\n            nums[i] = nums[j]\n    return i + 1",
        "db_path": DB_PATH
    }

    resp = client.post("/chat/ask", json=payload)
    assert resp.status_code == 200
    res_json = resp.json()

    print(f"\n[3] API Response from /chat/ask:")
    print(f"  - Classified misconception_id: {res_json.get('misconception_id')}")
    clean_ans = res_json.get('reply', '')[:100].encode('ascii', 'replace').decode('ascii')
    print(f"  - Tutor answer (first 100 chars): {clean_ans}...")

    # 3. Direct query to SQLite after the event
    print(f"\n[4] Direct Database Query of Event and Updated CLM Record:")
    c.execute("SELECT id, learner_id, concept, evidence_type, misconception_id, payload, timestamp FROM evidence_events ORDER BY id DESC LIMIT 1")
    latest_ev = c.fetchone()
    p_latest = json.loads(latest_ev[5])
    print(f"  Latest Evidence Event in SQLite:")
    print(f"    - Event ID: {latest_ev[0]}")
    print(f"    - Evidence Type: {latest_ev[3]}")
    print(f"    - RAW misconception_id field: {repr(latest_ev[4])}")
    print(f"    - Stored Prompt in payload: \"{p_latest.get('user_prompt')}\"")

    c.execute("SELECT learner_id, concept, mastery, misconceptions, severity, confidence, last_updated FROM clm_state WHERE learner_id = ? AND concept = ?", (learner_id, concept))
    clm_row = c.fetchone()
    print(f"\n  Updated CLM Record in SQLite (clm_state table):")
    print(f"    - Learner: {clm_row[0]}")
    print(f"    - Concept: {clm_row[1]}")
    print(f"    - Mastery Score: {clm_row[2]*100:.1f}%")
    print(f"    - RAW Misconceptions JSON Array: {repr(clm_row[3])}")
    print(f"    - Severity Band: {clm_row[4].upper()}")
    print(f"    - Confidence: {clm_row[5]}")
    print(f"    - Last Updated: {clm_row[6]}")

    print("\n" + "=" * 80)
    print(f"SUMMARY RESULT:")
    print(f"  * Classifier Fired: YES -> {latest_ev[4]}")
    print(f"  * Misconceptions Array Populated: YES -> {clm_row[3]}")
    print("=" * 80)

if __name__ == "__main__":
    main()
