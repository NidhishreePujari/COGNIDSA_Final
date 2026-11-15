"""Generate 12 real LLM quizzes and build the Metric 6 / Metric 7 review sheets.

Each prompt generates one quiz via /quiz/generate (harness server on 8766,
eval DB). The falsified client payload (questions WITHOUT keys) is saved to
eval/results/quiz_payloads.json. From it we build:

  - review_metric6_quiz_validity.md : the human review sheet for quiz
    validity (well-formed, on-concept, target sensible).
  - review_metric7_answer_keys_pending.md : the same questions plus an
    EMPTY 'your answer' column — the user fills in their independent
    answers BEFORE any key is revealed.

After the user's answers are saved into
eval/results/metric7_user_answers.json, run eval/compare_answer_keys.py to
grade the stored keys against them.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fixtures_quiz_prompts import PROMPTS  # noqa: E402

BASE = "http://127.0.0.1:8766"
EVAL_DB = str(ROOT / "eval" / "eval_db.sqlite")
PAYLOADS = ROOT / "eval" / "results" / "quiz_payloads.json"
SHEET6 = ROOT / "eval" / "results" / "review_metric6_quiz_validity.md"
SHEET7 = ROOT / "eval" / "results" / "review_metric7_answer_keys_pending.md"


def post(path, body):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as res:
        return json.loads(res.read().decode("utf-8") or "{}")


def main() -> int:
    payloads = []
    for i, p in enumerate(PROMPTS, 1):
        learner = f"eval_quiz_{p['id'].lower()}"
        print(f"[{i}/12] generating quiz for {p['id']} ({p['concept']}) ...")
        t0 = time.time()
        try:
            quiz = post("/quiz/generate", {
                "learner_id": learner, "concept": p["concept"],
                "problem": p["problem"], "code": p["code"], "db_path": EVAL_DB,
            })
            ok = bool(quiz.get("quiz_id")) and len(quiz.get("questions") or []) == 3
        except Exception as exc:
            print(f"    ERROR: {exc}")
            quiz, ok = {"error": str(exc)}, False
        print(f"    quiz_id={quiz.get('quiz_id')} ok={ok} ({time.time() - t0:.1f}s)")
        payloads.append({"prompt_id": p["id"], "concept": p["concept"],
                         "problem": p["problem"], "learner_code": p["code"],
                         "quiz_id": quiz.get("quiz_id"), "ok": ok,
                         "questions": quiz.get("questions") or []})

    PAYLOADS.parent.mkdir(parents=True, exist_ok=True)
    PAYLOADS.write_text(json.dumps(payloads, indent=2), encoding="utf-8")

    # ------------------------------------------------- Metric 6 sheet
    lines6 = [
        "# Metric 6 — Quiz Validity Review Sheet (manual judgement)",
        "",
        "Review each generated quiz question against this frozen checklist.",
        "Mark PASS or FAIL per criterion; a question counts as valid only if",
        "all four criteria pass. Score = valid questions / total questions.",
        "",
        "**Checklist (frozen before generation):**",
        "1. Well-formed: text is clear; options are mutually exclusive and answerable.",
        "2. On-concept: the question tests the intended DSA concept (recursion / sorting / two-pointer arrays).",
        "3. Single-defensible-answer: for MCQ exactly one option is defensible; for MSQ the correct set is unambiguous.",
        "4. Target sensible: the labelled target misconception is the one the question actually probes.",
        "",
    ]
    for p in payloads:
        lines6.append(f"## {p['prompt_id']} — {p['concept']} — quiz `{p['quiz_id']}`")
        lines6.append(f"Problem: {p['problem']}")
        for qi, q in enumerate(p["questions"], 1):
            lines6.append("")
            lines6.append(f"### Q{qi} ({q.get('q_type', '?')})")
            lines6.append(str(q.get("text", "")))
            for oi, opt in enumerate(q.get("options") or [], 1):
                lines6.append(f"   {oi}. {opt}")
            lines6.append("   - [ ] 1 well-formed  - [ ] 2 on-concept  - [ ] 3 single-defensible-answer  - [ ] 4 target sensible")
            lines6.append(f"   Your notes: ______")
        lines6.append("")
    SHEET6.write_text("\n".join(lines6), encoding="utf-8")

    # ------------------------------------------------- Metric 7 sheet
    lines7 = [
        "# Metric 7 — Answer-Key Accuracy: independent answers (fill BEFORE seeing keys)",
        "",
        "Answer each MCQ/MSQ below from your OWN knowledge. Do NOT look at the",
        "answer keys — they stay sealed until your answers are frozen.",
        "MCQ: write the ONE option number. MSQ: write ALL option numbers that",
        "apply, comma separated (e.g. `1,3`). The interview question (Q3) is",
        "judged separately by the LLM and does not need a written answer here.",
        "",
        "When done, copy your answers into eval/results/metric7_user_answers.json",
        "in this shape:",
        '  {"QZ-01": {"q0": "1", "q1": "2,4"}, ...}',
        "",
        "Then run: .venv\\Scripts\\python.exe eval\\compare_answer_keys.py",
        "",
    ]
    for p in payloads:
        lines7.append(f"## {p['prompt_id']} — {p['concept']} — quiz `{p['quiz_id']}`")
        lines7.append(f"Problem: {p['problem']}")
        for qi, q in enumerate(p["questions"][:2], 1):
            lines7.append("")
            lines7.append(f"### Q{qi} ({q.get('q_type', '?')})")
            lines7.append(str(q.get("text", "")))
            for oi, opt in enumerate(q.get("options") or [], 1):
                lines7.append(f"   {oi}. {opt}")
            lines7.append(f"   YOUR ANSWER: ______")
        lines7.append("")
    SHEET7.write_text("\n".join(lines7), encoding="utf-8")

    good = sum(1 for p in payloads if p["ok"])
    print(f"\nGenerated {good}/12 quizzes.")
    print(f"Sheets -> {SHEET6.name}, {SHEET7.name}; payloads -> {PAYLOADS.name}")
    return 0 if good == 12 else 1


if __name__ == "__main__":
    sys.exit(main())
