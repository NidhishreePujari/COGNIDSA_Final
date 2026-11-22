# CogniDSA — Final Evaluation Results

| # | Metric | Final Result |
|---|--------|--------------|
| 1 | Misconception Detection (Macro F1) | **87.1%** (Accuracy 87.0%, N = 69, 69/69 online LLM calls) |
| 2 | Workflow Success | **25/25 = 100%** |
| 3 | Tool Success | **54/54 = 100%** |
| 4 | Visualization Selection | **25/25 = 100%** |
| 5 | Intervention Accuracy | **12/12 = 100%** |
| 6 | Quiz Validity | Manual review sheet ready (36 questions) |
| 7 | Answer-Key Accuracy | Manual review sheet ready (24 MCQ/MSQ keys, sealed) |
| 8 | Grading Accuracy | **31/36 = 86.1%** (Objective 24/24 = 100%; Interview judge 7/12) |
| 9 | Execution Correctness | **28/28 = 100%** (14 correct + 14 buggy) |
| 10 | Trace Accuracy | **17/17 = 100%** (6 programs, 17 milestones) |
| 11 | P95 Latency (warm) | **122.4 s** (P50 = 17.9 s, P90 = 40.6 s, max = 180.0 s, cold = 7.3 s) |

## Metric 1 — Per-Class F1 (N = 69, 16 classes)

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

## Metric 3 — Tool Success by Endpoint (54 calls)

| Endpoint | Result |
|----------|--------|
| /learners | 9/9 |
| /test/start | 9/9 |
| /test/evaluate | 9/9 |
| /chat/ask | 9/9 |
| /quiz/generate | 9/9 |
| /quiz/submit | 9/9 |

## Metric 8 — Grading Breakdown (36 cases)

| Kind | Result |
|------|--------|
| Objective (MCQ/MSQ) | 24/24 = 100% |
| Interview (LLM judge) | 7/12 |
| **Total** | **31/36 = 86.1%** |

## Metric 11 — Latency (30 runs, real /session pipeline)

| Statistic | Value |
|-----------|-------|
| Cold (run 1) | 7.3 s |
| Warm P50 | 17.9 s |
| Warm P90 | 40.6 s |
| Warm P95 | 122.4 s |
| Max | 180.0 s (1 client timeout; 29/30 completed) |
| Mean (all) | 26.7 s |
path: C:\Users\nidhi\OneDrive\Documents\CogniDSA_EnhancedUI\EnhancedUI_CogniDSA\eval\FINAL_RESULTS_TABLE.md