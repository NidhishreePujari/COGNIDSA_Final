"""Verify /quiz/state returns the stored result for finished quizzes, and that
a second generate attempt (409) is handled by the renderer's completed panel."""
import os
import sys
import time

sys.path.insert(0, ".")
sys.path.insert(0, "src")

from fastapi.testclient import TestClient
from clm_store import init_db, upsert_learner_concept
import server

db = os.path.join(os.environ.get("TEMP", "."), "quiz_done_check.db")
if os.path.exists(db):
    os.remove(db)
init_db(db)
upsert_learner_concept(learner_id="done_check", concept="sorting", mastery=0.6,
                       misconceptions=["SORT-01"], severity="low", confidence=0.5,
                       misconception_scores={"SORT-01": 45}, db_path=db)
client = TestClient(server.app)

# 1. fresh state -> absent
st = client.get("/quiz/state", params={"learner_id": "done_check", "concept": "sorting", "db_path": db}).json()
print("fresh state:", st)
assert st["status"] == "absent"

# 2. generate a quiz
res = client.post("/quiz/generate", json={"learner_id": "done_check", "concept": "sorting",
    "problem": "Sort colors with a Dutch flag partition.",
    "code": "def sort_colors(nums):\n    nums.sort()\n    return nums\n", "db_path": db})
assert res.status_code == 200, res.status_code
quiz = res.json()
print("generated:", quiz["quiz_id"], "questions:", len(quiz["questions"]))

# 3. state while open -> falsified questions present
st = client.get("/quiz/state", params={"learner_id": "done_check", "concept": "sorting", "db_path": db}).json()
print("open state keys:", sorted(st.keys()), "| status:", st["status"])
assert st["status"] == "open" and "questions" in st

# 4. submit it (one MCQ + one MSQ correct, one interview)
answers = [
    {"q_index": 0, "selected": 0, "response_time_ms": 1000},
    {"q_index": 1, "selected": [0, 1], "response_time_ms": 1000},
    {"q_index": 2, "answer": "The recursion never terminates because the base case n<=1 is missing; each call multiplies by n forever, so the stack overflows.", "response_time_ms": 1000},
]
sub = client.post("/quiz/submit", json={"learner_id": "done_check", "concept": "sorting",
    "quiz_id": quiz["quiz_id"], "answers": answers, "db_path": db})
print("submit status:", sub.status_code)
assert sub.status_code == 200, sub.text

# 5. state after submission -> submitted + results
st = client.get("/quiz/state", params={"learner_id": "done_check", "concept": "sorting", "db_path": db}).json()
print("submitted state keys:", sorted(st.keys()), "| status:", st["status"])
assert st["status"] == "submitted"
assert isinstance(st.get("results"), list) and len(st["results"]) == 3
for r in st["results"]:
    print("  q", r["q_index"], r["q_type"], "passed=", r["passed"], "| why:", (r.get("why") or "")[:60])

# 6. regenerate -> 409 (retake block still enforced)
regen = client.post("/quiz/generate", json={"learner_id": "done_check", "concept": "sorting",
    "problem": "Sort colors with a Dutch flag partition.",
    "code": "def sort_colors(nums):\n    nums.sort()\n    return nums\n", "db_path": db})
print("regenerate status:", regen.status_code, "| detail:", regen.json().get("detail", "")[:80])
assert regen.status_code == 409

print("\nALL SERVER CHECKS PASSED")
