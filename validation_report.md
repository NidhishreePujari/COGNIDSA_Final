# CogniDSA Phase 6 — Validation & Metric Report

This report summarizes the end-to-end evaluation of CogniDSA across 5 synthetic learner personas 
exercising the full Phase 1–5 pipeline loop (Evidence Capture -> MSS Engine -> CLM Store -> Orchestration).

## 1. Persona Evaluation Results

| Persona | Learner ID | Concept | Expected Severity | Actual Severity | Match Status |
|---|---|---|---|---|---|
| `high_recursion_misconception` | `learner_high_rec` | `recursion` | **high** | **high** | ✅ PASS |
| `moderate_pointer_misconception` | `learner_mod_ptr` | `arrays_two_pointer` | **moderate** | **moderate** | ✅ PASS |
| `low_sorting_misconception` | `learner_low_sort` | `sorting` | **low** | **moderate** | ⚠️ MISMATCH |
| `control_no_misconception` | `learner_ctrl_clean` | `recursion` | **low** | **low** | ✅ PASS |
| `mixed_multi_concept_recursion` | `learner_mixed` | `recursion` | **high** | **moderate** | ⚠️ MISMATCH |
| `mixed_multi_concept_pointers` | `learner_mixed` | `arrays_two_pointer` | **moderate** | **low** | ⚠️ MISMATCH |

## 2. Overall Detection Quality Metrics

| Metric | Value | Description |
|---|---|---|
| **Catch Rate (Recall)** | `75.0%` | Proportion of true misconceptions correctly detected |
| **False Alarm Rate** | `50.0%` | Proportion of clean learners incorrectly flagged |
| **Precision** | `75.0%` | Accuracy of positive misconception flags |
| **F1 Score** | `0.7500` | Harmonic mean of Precision and Catch Rate |

### Confusion Matrix Counts
- **True Positives (TP)**: `3`
- **False Positives (FP)**: `1`
- **False Negatives (FN)**: `1`
- **True Negatives (TN)**: `1`

## 3. Weight Fitting Optimization

Comparison between original hand-picked starting weights and regression-fitted weights:

| Signal Type | Hand-Picked Weight | Fitted Weight | Change |
|---|---|---|---|
| `code_error` | `0.3500` | `0.8183` | `+0.4683` |
| `quiz_error` | `0.3000` | `0.0000` | `-0.3000` |
| `chat_confusion` | `0.2000` | `0.1817` | `-0.0183` |
| `viz_hesitation` | `0.1500` | `0.0000` | `-0.1500` |

> [!NOTE]
> Fitted weights sum to exactly `1.0` and are exposed as an opt-in override via `mss_engine.fit_weights()`.
