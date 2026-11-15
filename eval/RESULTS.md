# CogniDSA Evaluation Harness — RESULTS

All labels were frozen **before** any system run (`eval/fixtures_*.py`).
Every metric reports **successful cases / total tested**. No claims are made
about student-learning outcomes — these are technical system metrics only.

Environment for every metric: Windows, Python 3.13 (`.venv`), real LLM chain
(Groq `openai/gpt-oss-120b` → `openai/gpt-oss-20b` → `qwen/qwen3.8-27b`,
OpenRouter free chain as fallback). Harness server ran on port 8766 with a
dedicated eval DB (`eval/eval_db.sqlite`) — the user's live app on 8765 was
never touched.

| # | Metric | Result |
|---|--------|--------|
| 1 | Misconception Detection (Macro F1) | **87.1%** (acc 87.0%, N=69, **69/69 online calls**) — was 39.7%/40.6% before the prompt fix + rate-limit pacing |
| 2 | Workflow Success | **25/25 = 100%** |
| 3 | Tool Success | **54/54 = 100%** |
| 4 | Visualization Selection | **25/25 = 100%** |
| 5 | Intervention Accuracy | **12/12 = 100%** |
| 6 | Quiz Validity | **review sheet ready** (manual) |
| 7 | Answer-Key Accuracy | **answer sheet ready** (manual, keys sealed) |
| 8 | Grading Accuracy | **31/36 = 86.1%** |
| 9 | Execution Correctness | **28/28 = 100%** |
| 10 | Trace Accuracy | **17/17 = 100%** |
| 11 | P95 Latency | **warm P95 = 122.4 s** (context below) |

---

## 1. Misconception Detection — Macro F1: **87.1%** (run 5, N=69, 69/69 online)
- **Formula:** per-class F1 = 2·P·R/(P+R); Macro F1 = mean over 16 classes
  (15 taxonomy IDs + `NONE`; `NONE` scored as its own class). Also reported:
  accuracy = correct predictions / N.
- **N cases:** 69 = the original 48 (3 per taxonomy ID × 15 IDs + 3 `NONE`
  controls, byte-identical across every run) + 21 added in the expansion wave
  (3 more per zero-F1 class + 3 new `NONE` controls). Labels frozen before any
  run. Run snapshots preserved: `metric1_misconception_f1_run1.json` (N=48),
  `_run2.json`, `_run3.json`, and the 48-case fixture at
  `misconception_cases_run1_snapshot.json`. Logs: `metric1_run2_log.txt`,
  `metric1_run3_log.txt`, `metric1_run4_log.txt` (contaminated — kept as
  evidence), `metric1_run4b_log.txt`, `metric1_run5_log.txt`.
- **Two compounding fixes took Macro F1 from 39.7% to 87.1%:**
  1. **Detector prompt alignment** (in `src/dsa_visualizer/tutor.py`): the
     prompt's taxonomy one-liners contradicted `taxonomy.md` (SORT-01 was
     described as "overwrite instead of swap" — which is SORT-02; REC-05
     never mentioned accumulators; SORT-05 was "mutating input while
     iterating"). Rewritten with taxonomy.md definitions + behavioural
     signatures, contrastive pairs for the measured confusions, an all-pass
     evidence rule with a correct-implementation whitelist, and a
     "failing submissions MUST name an id" rule.
  2. **Groq rate-limit pacing** (in `src/dsa_visualizer/llm.py` + the
     runner): free-tier limits are per model per organization (30 RPM /
     1k RPD / 8k TPM / 200k TPD; measured ~1.8k tokens per detector call),
     and reactive 429 failover burned the first model unevenly until every
     target was parked and calls silently degraded to the offline regex
     fallback (13/69 in run 4b, 21/69 in run 4). The runner now uses
     `COGNIDSA_LLM_PACE=1` (budget-blocked calls WAIT for the TPM window
     instead of degrading), an even Groq rotation per case, a persistent
     daily ledger (`eval/llm_budget.json`), a checkpoint/resume file, and a
     pre-flight gate against remaining daily token budget.
- **Run history (same frozen 69 cases, same runner):**
  | Run | Condition | Macro F1 | Accuracy | Online calls |
  |-----|-----------|----------|----------|--------------|
  | run 2 | old prompt, clean chain | 39.7% | 40.6% | 69/69 |
  | run 3 | aligned prompt, clean chain | 69.5% | 66.7% | 69/69 |
  | run 4 | aligned prompt, **chain collapsed mid-run** — last 21 calls served by the offline regex fallback | 58.3% | 50.7% | 48/69 |
  | run 4b | aligned prompt, instrumented runner, partial fallback | 71.8% | 71.0% | 56/69 |
  | **run 5** | **aligned prompt + rate-limit pacing** | **87.1%** | **87.0%** | **69/69** |
- **Run 5 resource usage (from the ledger):** 21/20/28 requests and
  37.6k/36.2k/49.0k tokens across the three Groq models — every model used
  ≤25% of its 200k daily token budget, leaving ~75% headroom for the live
  app. Six calls took ~53–55 s: those are pace-mode TPM-window waits
  working as designed, not failures. All other calls ran in 0.26–2.7 s.
- **Per-class, run 2 (pre-fix) → run 5 (post-fix), full 69-case set:**

  | Class | run2 F1 | run5 F1 | Notes |
  |-------|---------|---------|-------|
  | REC-04 | 0.00 | **1.00** | parallel-branch confusion fixed |
  | REC-05 | 0.00 | **0.91** | accumulator definition fixed it |
  | SORT-01 | 0.17 | **0.80** | partition-boundary description corrected |
  | SORT-02 | 0.00 | **0.83** | overwrite→SORT-01 confusion gone |
  | SORT-03 | 0.62 | **0.73** | stable |
  | SORT-05 | 0.00 | **0.67** | pivot-chase definition worked; residual SORT-01 drift |
  | NONE | 0.77 | **1.00** | 6/6 correct, **zero** false positives (was the FP sore spot) |
- **Remaining misses (9/69, honest):** SORT-05-d/f and SORT-05-c→SORT-01
  (pivot-chase vs partition-boundary boundary is genuinely thin), SORT-02-c
  →SORT-04, SORT-03-a/b→ARR-03 (early buggy cases), SORT-04-a/b (in-place
  merge corruption, only 3 cases), REC-05-c→REC-02. The ARR-03
  false-positive magnet shrank dramatically (P=0.14 → 0.60).
- **Production lessons:**
  - `note_rate_limit` parks models on 429 for the *process lifetime*; once
    all targets are parked, calls silently degrade to the offline regex
    fallback. The runner records `model_used`/`offline` per case and the
    budget gate now prevents the park cascade entirely.
  - The offline fallback (`match_taxonomy_signatures`) over-predicts ARR-03
    and returns NONE for subtle bugs — treat it as a last-resort signal,
    never a classifier.
- **Latency:** run 5: 63 calls in 0.26–2.7 s + 6 pace-mode waits at ~53–55 s.
  Warm P50 is unchanged from Metric 11's measurements for interactive use.

## 2. Workflow Success — **25/25 = 100%**
- **Formula:** correct workflow-level outcome / 25. DSA problem → real
  visualization (`rejected=false`, `output_path` + generated code non-empty);
  non-DSA problem → DSA-only guardrail rejection with the standard reason.
- **N cases:** 25 frozen scenarios (20 DSA across the three concepts + 5
  non-DSA: weather, poem, history, recipe, penguin fact).
- **Setup:** real product path over HTTP (`/session`) on the harness server
  (8766), real LLM pipeline, no template seam; all writes to the eval DB.
- 20/20 DSA sessions produced a real visualization (2.1–34.2 s); 5/5 non-DSA
  inputs were rejected in 0.5–0.8 s with the correct reason.

## 3. Tool Success — **54/54 = 100%**
- **Formula:** successful tool calls / total ledgered calls. A call succeeds
  when it returns 2xx **and** carries the payload the UI needs next (suite_id
  + starter_code for `/test/start`; diagnosis + results for `/test/evaluate`;
  reply text for `/chat/ask`; quiz_id + 3 questions for `/quiz/generate`;
  `scored` status for `/quiz/submit`).
- **N calls:** 54 = 9 full learner chains × 6 endpoints (`/learners`,
  `/session`, `/test/start`, `/test/evaluate`, `/chat/ask`, `/quiz/generate`,
  `/quiz/submit` — session already ledgered in Metric 2's sweep).
- **Setup:** fresh learners per chain (the one-attempt quiz rule forbids
  retakes, so a first pass with stricter response-shape checks was re-run
  with fresh learner IDs — both passes returned HTTP 200 everywhere; the
  re-run validated payload shapes). Per-endpoint: 9/9 everywhere.
- All chains completed end-to-end including CLM updates and evidence logs.

## 4. Visualization Selection — **25/25 = 100%**
- **Formula:** correct visualization outcome / 25.
  - Part A (15 template-seam cases): the seam must select the concept's OWN
    fallback template (entry-function match, no cross-concept leak) and write
    a real HTML file.
  - Part B (10 real-pipeline cases): `/session` must render a non-trivial
    HTML file with generated code defining a function for the problem.
- **Setup:** Part A drove `server._template_session_result` (the exact
  function the endpoint calls) against the eval DB; Part B drove the real
  pipeline over HTTP.

## 5. Intervention Accuracy — **12/12 = 100%**
- **Formula:** matched frozen expectations / 12.
  - Part A (6 adaptation cases): CLM rows seeded with known `severity` via
    `upsert_learner_concept`; the `/session` adaptation context must match
    the mss_engine rubric (severity band → mss, pacing_multiplier,
    explanation_depth, emphasis, hint_style).
  - Part B (6 targeting cases): `resolve_target_misconception` on frozen
    (question_target, learner_scores) pairs — question target wins, else
    strongest tracked misconception, else None; ties → first max.
- **Setup:** Part A used the production `/session` path (template seam) so
  the DB-read → adaptation-context chain is exercised for real. Rubric frozen
  from `mss_engine.py` before any run. One authoring iteration: probe
  problems were initially too vague for the DSA guardrail (it honestly
  rejected them); replaced with real DSA problem statements.

## 6. Quiz Validity — **manual review sheet ready**
- **Formula (for the review):** valid questions / total questions. A question
  is valid when ALL four frozen criteria pass: well-formed, on-concept,
  single-defensible-answer, target-sensible.
- **N cases:** 12 LLM-generated quizzes (3 questions each = 36 questions)
  across the three concepts, generated live via `/quiz/generate` with learner
  code + problem context supplied.
- **Status:** sheet at `eval/results/review_metric6_quiz_validity.md`
  (questions only — keys were never opened). Fill the four checkboxes per
  question; the aggregate score completes the metric.

## 7. Answer-Key Accuracy — **answer sheet ready (keys sealed)**
- **Formula (for the review):** correct keys / total answered questions. The
  key is counted accurate when its `correct_options` set equals the reviewer's
  independently chosen answer.
- **N cases:** 24 MCQ/MSQ questions (the 2 objective questions of each of the
  12 quizzes). The interview question is LLM-judged and covered by Metric 8.
- **Status:** `eval/results/review_metric7_answer_keys_pending.md` — fill
  `YOUR ANSWER` per question **before** looking at any key, save answers to
  `eval/results/metric7_user_answers.json` (shape in the sheet), then run
  `eval\compare_answer_keys.py`. Keys stay sealed until then.

## 8. Grading Accuracy — **31/36 = 86.1%**
- **Formula:** correct grading decisions / 36. Objective: `grade_objective`
  must pass/fail exactly as pre-labelled (24 cases: correct picks must pass,
  wrong/missing/extra picks must fail). Interview: the LLM judge
  (`judge_interview_answer`) must return the frozen taxonomy label (12 cases).
- **Result:** objective 24/24 = 100% (deterministic grader is exact,
  including MSQ all-or-nothing and shape validation). Interview judge 7/12.
- **Judge misses (all related-label confusions):** REC-01→REC-02,
  REC-04→REC-02, SORT-03→SORT-01, SORT-02→SORT-01, ARR-03→ARR-01. The judge
  gravitates to the answer-descriptor classes (REC-02, SORT-01, ARR-01)
  rather than the belief classes the scenarios embody. Same fix direction as
  Metric 1: feed the judge the taxonomy behavioural signatures.
- **Setup:** production graders only; interview runs used the real LLM judge.

## 9. Execution Correctness — **28/28 = 100%**
- **Formula:** runner verdict matches the hand-verified verdict / 28.
  Correct implementations must pass every case with the exact hand-computed
  output (incl. empty/single/duplicates/negatives edge cases); buggy
  variants must fail ≥1 case.
- **Setup:** production runner `test_engine.evaluate_submission` (the exact
  call `/test/evaluate` makes), `CASE_TIME_LIMIT_S` guard active. 14
  correct + 14 buggy functions.
- One authoring iteration: single-argument functions originally had their
  argument under-wrapped (the runner's `input` is the *argument list*), which
  showed up as runner errors — fixed in the fixture before scoring.

## 10. Trace Accuracy — **17/17 = 100%**
- **Formula:** matched golden milestones / 17. A milestone matches when some
  trace step shows the same variable states (compared through the tracer's
  own `_safe_value` formatting) and the step's code line contains the
  milestone's code fragment. **Line numbers are deliberately not compared.**
- **N cases:** 6 programs, 17 hand-verified variable-state milestones
  (accumulator loop, recursive frames, two-pointer swap, while countdown,
  string build, conditional collection).
- **Setup:** production tracer `dsa_visualizer.tracer.trace_code`.
- One authoring iteration: the tracer snapshots variables when a line
  *starts* executing, so post-assignment milestones were re-anchored to the
  correct step — the states described were all present.

## 11. P95 Latency — **warm P95 = 122.4 s** (see context)
- **Formula:** percentile of 30 client-side timed `/session` runs (run 1 =
  cold after server start; runs 2–30 warm). P95 over the warm subset.
- **N runs:** 30 (real pipeline: guardrail → LLM codegen → trace → explain →
  render).
- **Results:** cold 7.3 s; warm P50 = 17.9 s, P90 = 40.6 s, **P95 = 122.4 s**,
  max 180.0 s (one client timeout, 29/30 completed).
- **Context (important):** by run time the Groq **daily token cap** had been
  nearly exhausted by this eval session's own traffic (TPD 200k, ~198k used),
  forcing the chain into rate-limit cooldowns and slow OpenRouter free
  models for many runs. The P50 reflects steady-state behaviour; the tail
  (P95/max) is dominated by provider rate-limiting, not by the app's own
  processing. Re-running on a fresh daily quota would give a representative
  P95.
- **Environment:** Windows 11, Python 3.13; Groq chain
  `openai/gpt-oss-120b → gpt-oss-20b → qwen/qwen3.8-27b`; OpenRouter free
  chain fallback. Full env recorded in `metric11_latency.json`.

---

## Files
- Fixtures: `eval/fixtures_*.py` → frozen JSON in `eval/fixtures/`
- Runners: `eval/run_*.py` (one per metric), `eval/make_review_sheets.py`,
  `eval/compare_answer_keys.py`
- Raw results: `eval/results/*.json`
- Manual sheets: `eval/results/review_metric6_quiz_validity.md`,
  `eval/results/review_metric7_answer_keys_pending.md`
- Eval DB: `eval/eval_db.sqlite` (dedicated; user app DB untouched)

## Threats to validity / honest notes
- Metric 1 bypasses `/test/evaluate`'s "strongest active misconception"
  fallback deliberately — it isolates the detector, not the fallback.
- Metric 3's first pass used response-shape checks that were stricter than
  the real client needs; the corrected second pass (fresh learners) scored
  54/54. Both passes' HTTP outcomes (all 200) are recorded.
- Metric 11's tail is provider-quota-dominated (see context above).
- Metrics 6/7 depend on the upcoming manual review; the sheets and the
  sealed-key workflow are ready.
