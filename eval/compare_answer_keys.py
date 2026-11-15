"""Metric 7 — Answer-Key Accuracy (run AFTER the user freezes answers).

The user answered every MCQ/MSQ from their OWN knowledge (sheet:
eval/results/review_metric7_answer_keys_pending.md) and copied the answers
into eval/results/metric7_user_answers.json. Only now are the stored keys
opened and compared: a key is CORRECT when the key's correct option set
equals the user's independently chosen set (interview Q3 is excluded — it is
LLM-judged, covered by Metric 8).

Usage:
  .venv\\Scripts\\python.exe eval\\compare_answer_keys.py

Result = correct keys / total answered questions.
Written to eval/results/metric7_answer_keys.json.
"""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_DB = ROOT / "eval" / "eval_db.sqlite"
PAYLOADS = ROOT / "eval" / "results" / "quiz_payloads.json"
ANSWERS = ROOT / "eval" / "results" / "metric7_user_answers.json"
OUT = ROOT / "eval" / "results" / "metric7_answer_keys.json"


def main() -> int:
    if not ANSWERS.exists():
        print("No user answers found at", ANSWERS)
        print("Fill in review_metric7_answer_keys_pending.md first, then save your")
        print("answers as e.g. {\"QZ-01\": {\"q0\": \"1\", \"q1\": \"2,4\"}, ...}")
        return 1

    user = json.loads(ANSWERS.read_text(encoding="utf-8"))
    payloads = json.loads(PAYLOADS.read_text(encoding="utf-8"))

    rows = []
    agreed = total = 0
    with sqlite3.connect(str(EVAL_DB)) as conn:
        conn.row_factory = sqlite3.Row
        for p in payloads:
            pid = p["prompt_id"]
            quiz_id = p["quiz_id"]
            ua = user.get(pid)
            if not ua:
                rows.append({"id": pid, "quiz_id": quiz_id, "status": "no user answers"})
                continue
            row = conn.execute(
                "SELECT keys_json FROM quiz_sessions WHERE quiz_id = ?", (quiz_id,)
            ).fetchone()
            if not row:
                rows.append({"id": pid, "quiz_id": quiz_id, "status": "quiz row not found"})
                continue
            keys = json.loads(row["keys_json"])
            for qi in ("0", "1"):
                if qi not in ua:
                    continue
                key_set = sorted(int(x) for x in (keys[qi]["correct_options"] or []))
                try:
                    user_set = sorted(int(x.strip()) for x in str(ua[qi]).split(",") if x.strip())
                except ValueError:
                    rows.append({"id": pid, "quiz_id": quiz_id, "q": qi,
                                 "status": "unparseable user answer", "user": str(ua[qi])})
                    continue
                ok = user_set == key_set
                total += 1
                agreed += ok
                rows.append({
                    "id": pid, "quiz_id": quiz_id, "q": qi,
                    "user_answer": user_set, "key_correct": key_set,
                    "key_agrees": ok,
                    "key_why": keys[qi].get("why", ""),
                    "key_target": keys[qi].get("target", ""),
                })

    result = {
        "metric": "Answer-Key Accuracy",
        "n_questions": total,
        "agreed": agreed,
        "result": f"{agreed}/{total}",
        "rate": round(agreed / total, 4) if total else 0.0,
        "rows": rows,
        "setup": ("User answers were frozen BEFORE the keys were opened; a key "
                  "counts as accurate when its correct option set equals the "
                  "user's independently chosen set."),
    }
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"===== Metric 7: Answer-Key Accuracy =====")
    print(f"Result: {agreed}/{total} = {agreed / total:.1%}" if total else "no questions scored")
    print(f"Results -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
