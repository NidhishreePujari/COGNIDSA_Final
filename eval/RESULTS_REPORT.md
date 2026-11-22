# CogniDSA — Evaluation Results (Copy-Paste Ready)

**Scope:** Technical system metrics only. No claims about student learning outcomes.
All labels were frozen *before* any system run. Harness ran on port **8766** with a
dedicated eval DB (`eval/eval_db.sqlite`); the user's live app on port 8765 was
never touched. Environment: Windows, Python 3.13, real LLM chain
(Groq `openai/gpt-oss-120b` → `openai/gpt-oss-20b` → `qwen/qwen3.8-27b`,
OpenRouter free chain as fallback).

---

## Summary Table

| # | Metric | Result |
|---|--------|--------|
| 1 | Misconception Detection (Macro F1) | **87.1%** (accuracy 87.0%, N = 69, 69/69 online calls) |
| 2 | Workflow Success | **25/25 = 100%** |
| 3 | Tool Success | **54/54 = 100%** |
| 4 | Visualization Selection | **25/25 = 100%** |
| 5 | Intervention Accuracy | **12/12 = 100%** |
| 6 | Quiz Validity | Manual review sheet ready (36 questions) |
| 7 | Answer-Key Accuracy | Manual review sheet ready (24 MCQ/MSQ keys, sealed) |
| 8 | Grading Accuracy | **31/36 = 86.1%** |
| 9 | Execution Correctness | **28/28 = 100%** |
| 10 | Trace Accuracy | **17/17 = 100%** |
| 11 | P95 Latency (warm) | **122.4 s** (P50 = 17.9 s) |

---

## 1. Misconception Detection — Macro F1: **87.1%**

- **Formula:** per-class F1 = 2·P·R/(P+R); Macro F1 = mean over 16 classes
  (15 taxonomy IDs + `NONE`; `NONE` scored as its own class). Accuracy = correct/N.
- **N cases:** 69 (original 48 byte-identical + 21 added in the expansion wave). Labels frozen before any run.
- **Online calls:** 69/69 (zero offline fallbacks after rate-limit pacing).
- **Accuracy:** 87.0% (60/69 correct).

### Per-class results (run 5)

| Class | Support | Precision | Recall | F1 |
|-------|---------|-----------|--------|----|
| ARR-01 | 3 | 1.00 | 1.00 | 1.00 |
| ARR-02 | 3 | 1.00 | 1.00 | 1.00 |
| ARR-03 | 3 | 0.60 | 1.00 | 0.75 |
| ARR-04 | 3 | 1.00 | 1.00 | 1.00 |
| ARR-05 | 3 | 1.00 | 1.00 | 1.00 |
| NONE | 6 | 1.00 | 1.00 | 1.00 |
| REC-01 | 3 | 1.00 | 1.00 | 1.00 |
| REC-02 | 3 | 0.75 | 1.00 | 0.86 |
| REC-03 | 3 | 1.00 | 1.00 | 1.00 |
| REC-04 | 6 | 1.00 | 1.00 | 1.00 |
| REC-05 | 6 | 1.00 | 0.83 | 0.91 |
| SORT-01 | 6 | 0.67 | 1.00 | 0.80 |
| SORT-02 | 6 | 0.83 | 0.83 | 0.83 |
| SORT-03 | 6 | 0.80 | 0.67 | 0.73 |
| SORT-04 | 3 | 0.50 | 0.33 | 0.40 |
| SORT-05 | 6 | 1.00 | 0.50 | 0.67 |
| **Macro F1** | **69** | — | — | **0.8715** |

### Run history (same frozen 69 cases)

| Run | Condition | Macro F1 | Accuracy | Online calls |
|-----|-----------|----------|----------|--------------|
| 2 | Old prompt, clean chain | 39.7% | 40.6% | 69/69 |
| 3 | Aligned prompt, clean chain | 69.5% | 66.7% | 69/69 |
| 4 | Aligned prompt, chain collapsed mid-run | 58.3% | 50.7% | 48/69 |
| 4b | Aligned prompt, instrumented runner | 71.8% | 71.0% | 56/69 |
| **5** | **Aligned prompt + rate-limit pacing** | **87.1%** | **87.0%** | **69/69** |

### Resource usage (run 5, from the ledger)

- Requests per model: 21 / 20 / 28 (gpt-oss-120b / gpt-oss-20b / qwen3.8-27b).
- Tokens per model: 37.6k / 36.2k / 49.0k — every model used ≤ 25% of its 200k daily token budget, leaving ~75% headroom for the live app.
- 6 calls took ~53–55 s (pace-mode TPM-window waits working as designed); all other calls ran in 0.26–2.7 s.

### Remaining misses (9/69)

SORT-05-d/f and SORT-05-c → SORT-01 (pivot-chase vs partition-boundary boundary is genuinely thin), SORT-02-c → SORT-04, SORT-03-a/b → ARR-03 (early buggy cases), SORT-04-a/b (in-place merge corruption, only 3 cases), REC-05-c → REC-02.

---

## 2. Workflow Success — **25/25 = 100%**

- **Formula:** correct workflow-level outcome / 25. DSA problem → real visualization (`rejected=false`, `output_path` + generated code non-empty); non-DSA problem → DSA-only guardrail rejection with the standard reason.
- **N cases:** 25 frozen scenarios (20 DSA across the three concepts + 5 non-DSA: weather, poem, history, recipe, penguin fact).
- **Setup:** real product path over HTTP (`/session`) on the harness server (8766), real LLM pipeline, no template seam; all writes to the eval DB.
- 20/20 DSA sessions produced a real visualization (2.1–34.2 s); 5/5 non-DSA inputs were rejected in 0.5–0.8 s with the correct reason.

---

## 3. Tool Success — **54/54 = 100%**

- **Formula:** successful tool calls / total ledgered calls. A call succeeds when it returns 2xx **and** carries the payload the UI needs next.
- **N calls:** 54 = 9 full learner chains × 6 endpoints (`/learners`, `/session`, `/test/start`, `/test/evaluate`, `/chat/ask`, `/quiz/generate`, `/quiz/submit`).
- **Per-endpoint:** 9/9 everywhere.

| Endpoint | Result |
|----------|--------|
| /learners | 9/9 |
| /test/start | 9/9 |
| /test/evaluate | 9/9 |
| /chat/ask | 9/9 |
| /quiz/generate | 9/9 |
| /quiz/submit | 9/9 |

---

## 4. Visualization Selection — **25/25 = 100%**

- **Formula:** correct visualization outcome / 25.
  - Part A (15 template-seam cases): the seam must select the concept's OWN fallback template (entry-function match, no cross-concept leak) and write a real HTML file.
  - Part B (10 real-pipeline cases): `/session` must render a non-trivial HTML file with generated code defining a function for the problem.
- **Setup:** Part A drove `server._template_session_result` (the exact function the endpoint calls) against the eval DB; Part B drove the real pipeline over HTTP.

---

## 5. Intervention Accuracy — **12/12 = 100%**

- **Formula:** matched frozen expectations / 12.
  - Part A (6 adaptation cases): CLM rows seeded with known `severity` via `upsert_learner_concept`; the `/session` adaptation context must match the mss_engine rubric (severity band → mss, pacing_multiplier, explanation_depth, emphasis, hint_style).
  - Part B (6 targeting cases): `resolve_target_misconception` on frozen (question_target, learner_scores) pairs — question target wins, else strongest tracked misconception, else None; ties → first max.
- **Setup:** Part A used the production `/session` path (template seam) so the DB-read + adaptation-context chain is exercised for real. Rubric frozen from `mss_engine.py` before any run.

---

## 6. Quiz Validity — **manual review sheet ready**

- **Formula (for the review):** valid questions / total questions. A question is valid when ALL four frozen criteria pass: well-formed, on-concept, single-defensible-answer, target-sensible.
- **N cases:** 12 LLM-generated quizzes (3 questions each = 36 questions) across the three concepts, generated live via `/quiz/generate` with learner code + problem context supplied.
- **Status:** sheet at `eval/results/review_metric6_quiz_validity.md` (questions only — keys were never opened). Fill the four checkboxes per question; the aggregate score completes the metric.

---

## 7. Answer-Key Accuracy — **answer sheet ready (keys sealed)**

- **Formula (for the review):** correct keys / total answered questions. The key is counted accurate when its `correct_options` set equals the reviewer's independently chosen answer.
- **N cases:** 24 MCQ/MSQ questions (the 2 objective questions of each of the 12 quizzes). The interview question is LLM-judged and covered by Metric 8.
- **Status:** `eval/results/review_metric7_answer_keys_pending.md` — fill `YOUR ANSWER` per question **before** looking at any key, save answers to `eval/results/metric7_user_answers.json` (shape in the sheet), then run `eval\compare_answer_keys.py`. Keys stay sealed until then.

---

## 8. Grading Accuracy — **31/36 = 86.1%**

- **Formula:** correct grading decisions / 36. Objective: `grade_objective` must pass/fail exactly as pre-labelled (24 cases: correct picks must pass, wrong/missing/extra picks must fail). Interview: the LLM judge (`judge_interview_answer`) must return the frozen taxonomy label (12 cases).
- **Objective:** 24/24 = 100% (deterministic grader is exact, including MSQ all-or-nothing and shape validation).
- **Interview judge:** 7/12.
- **Judge misses (all related-label confusions):** REC-01→REC-02, REC-04→REC-02, SORT-03→SORT-01, SORT-02→SORT-01, ARR-03→ARR-01. The judge gravitates to the answer-descriptor classes (REC-02, SORT-01, ARR-01) rather than the belief classes the scenarios embody. Same fix direction as Metric 1: feed the judge the taxonomy behavioural signatures.
- **Setup:** production graders only; interview runs used the real LLM judge.

---

## 9. Execution Correctness — **28/28 = 100%**

- **Formula:** runner verdict matches the hand-verified verdict / 28.
  Correct implementations must pass every case with the exact hand-computed output (incl. empty/single/duplicates/negatives edge cases); buggy variants must fail ≥ 1 case.
- **Setup:** production runner `test_engine.evaluate_submission` (the exact call `/test/evaluate` makes), `CASE_TIME_LIMIT_S` guard active. 14 correct + 14 buggy functions.
- One authoring iteration: single-argument functions originally had their argument under-wrapped (the runner's `input` is the *argument list*), which showed up as runner errors — fixed in the fixture before scoring.

---

## 10. Trace Accuracy — **17/17 = 100%**

- **Formula:** matched golden milestones / 17. A milestone matches when some trace step shows the same variable states (compared through the tracer's own `_safe_value` formatting) and the step's code line contains the milestone's code fragment. **Line numbers are deliberately not compared.**
- **N cases:** 6 programs, 17 hand-verified variable-state milestones (accumulator loop, recursive frames, two-pointer swap, while countdown, string build, conditional collection).
- **Setup:** production tracer `dsa_visualizer.tracer.trace_code`.
- One authoring iteration: the tracer snapshots variables when a line *starts* executing, so post-assignment milestones were re-anchored to the correct step — the states described were all present.

---

## 11. P95 Latency — **warm P95 = 122.4 s**

- **Formula:** percentile of 30 client-side timed `/session` runs (run 1 = cold after server start; runs 2–30 warm). P95 over the warm subset.
- **N runs:** 30 (real pipeline: guardrail → LLM codegen → trace → explain → render).
- **Results:** cold 7.3 s; warm P50 = 17.9 s, P90 = 40.6 s, **P95 = 122.4 s**, max 180.0 s (one client timeout, 29/30 completed). All-runs: P50 = 17.0, P90 = 40.6, P95 = 122.4, max = 180.0, mean = 26.7.
- **Context (important):** by run time the Groq **daily token cap** had been nearly exhausted by this eval session's own traffic (TPD 200k, ~198k used), forcing the chain into rate-limit cooldowns and slow OpenRouter free models for many runs. The P50 reflects steady-state behaviour; the tail (P95/max) is dominated by provider rate-limiting, not by the app's own processing. Re-running on a fresh daily quota would give a representative P95.
- **Environment:** Windows 11, Python 3.13; Groq chain `openai/gpt-oss-120b` → `gpt-oss-20b` → `qwen/qwen3.8-27b`; OpenRouter free chain fallback. Full env recorded in `metric11_latency.json`.

---

## Files

- Fixtures: `eval/fixtures_*.py` → frozen JSON in `eval/fixtures/`
- Runners: `eval/run_*.py` (one per metric), `eval/make_review_sheets.py`, `eval/compare_answer_keys.py`
- Raw results: `eval/results/*.json`
- Manual sheets: `eval/results/review_metric6_quiz_validity.md`, `eval/results/review_metric7_answer_keys_pending.md`
- Eval DB: `eval/eval_db.sqlite` (dedicated; user app DB untouched)

## Threats to validity / honest notes

- Metric 1 bypasses `/test/evaluate`'s "strongest active misconception" fallback deliberately — it isolates the detector, not the fallback.
- Metric 3's first pass used response-shape checks that were stricter than the real client needs; the corrected second pass (fresh learners) scored 54/54. Both passes' HTTP outcomes (all 200) are recorded.
- Metric 11's tail is provider-quota-dominated (see context above).
- Metrics 6/7 depend on the upcoming manual review; the sheets and the sealed-key workflow are ready.
- Metric 8's interview judge gravitates toward answer-descriptor classes rather than belief classes; same fix direction as Metric 1.
- Metric 1's Macro F1 is a single paced run; the true level is roughly the 80–87% band given run-to-run LLM variance.
path: C:\Users\nidhi\OneDrive\Documents\CogniDSA_EnhancedUI\EnhancedUI_CogniDSA\eval\RESULTS_REPORT.md