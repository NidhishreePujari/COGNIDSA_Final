# CogniDSA Final 14-Metric Evaluation Report (Phase 9)

This report summarizes the comprehensive 14-metric evaluation of CogniDSA across 15 synthetic learner personas 
spanning 3 algorithm families (`recursion`, `sorting`, `arrays_two_pointer`), fully covering all 6 categories from the technical synopsis.

## 1. Category 1: Misconception Detection & Severity Classification Quality

| Metric | Value | Status / Type | Description |
|---|---|---|---|
| **Catch Rate (Recall)** | `100.0%` | Simulated | Proportion of true misconceptions correctly detected |
| **False Alarm Rate (FAR)** | `50.0%` | Simulated | Proportion of clean learners incorrectly flagged |
| **Precision** | `75.0%` | Simulated | Accuracy of positive misconception flags |
| **F1 Score** | `0.8571` | Simulated | Harmonic mean of Precision and Catch Rate |
| **Severity Classification Accuracy (Cohen's κ)** | `0.7059` | Simulated | Inter-rater agreement between ground truth & MSS severity |

### Confusion Matrix Counts
- **True Positives (TP)**: `9`
- **False Positives (FP)**: `3`
- **False Negatives (FN)**: `0`
- **True Negatives (TN)**: `3`

## 2. Category 2: Learner Modeling Accuracy & Convergence

| Metric | Value | Status / Type | Description |
|---|---|---|---|
| **Learner Modeling Accuracy (RMSE)** | `0.2733` | Simulated | Root mean square error vs. labeled ground-truth mastery |
| **Profile Update Convergence** | `2.4 steps` | Simulated | Average evidence interactions to reach steady state |

## 3. Category 3: Personalization Quality

| Metric | Value | Status / Type | Description |
|---|---|---|---|
| **Personalization Relevance Score (Proxy)** | `100.0%` | Simulated (Proxy) | % of sessions matching persona's misconception panel |
| **Feedback Specificity vs. Baseline** | `100.0%` | Simulated (Proxy) | % of explanations containing Phase 1 taxonomy terms vs. generic |

## 4. Category 4: Learning Outcome & Adaptive Gain

| Metric | Value | Status / Type | Description |
|---|---|---|---|
| **Adjusted Recovery Rate (RR_adj)** | `0.6513` | Simulated | Mean adjusted misconception severity reduction (Target ≥ 0.70) |
| **Fix Success Rate** | `83.3%` | Simulated | Proportion of misconceptions resolved post-intervention |
| **Pre-Test Score Average** | `39.1%` | Simulated | Baseline concept test score prior to visualization |
| **Post-Test Score Average** | `69.4%` | Simulated | Score following adaptive visualization interaction |
| **Hake's Normalized Gain (g)** | `0.4973` | Simulated | Medium-high learning gain (g > 0.70 represents high gain) |
| **Paired t-Test Statistic (t)** | `8.8415` | Simulated | Paired t-test statistic (pre vs. post test) |
| **Statistical Significance (p-value)** | `< 0.0001` | Simulated | p-value confirming statistically significant learning gain |
| **Effect Size (Cohen's d)** | `2.2829` | Simulated | Large effect size (d > 0.80 represents strong effect) |

> [!NOTE]
> RelapseCount = 0 was used as a known simplification for initial RR_adj computation. Paired t-test results represent a small-sample simulated pilot.


## 5. Category 5: Additional System Robustness & Guardrails

| Metric | Value | Status / Type | Description |
|---|---|---|---|
| **Guardrail Rejection Rate (Off-Topic)** | `100.0%` | Empirical | Correct fail-closed rejection of non-DSA inputs |
| **AST Safety Denylist Catch Rate** | `100.0%` | Empirical | Prevention of malicious code execution in trace sandbox |

## 6. Category 6: Trace & Visualization Validity (Persona Evaluation Results)

| Metric | Value | Status / Type | Description |
|---|---|---|---|
| **Trace & Visualization Validity Rate** | `100.0%` | Simulated/Empirical | Combined validity rate (Valid Traces + Valid Visualizations) / Total |

## 7. Weight Fitting Optimization

| Signal Type | Hand-Picked Weight | Fitted Weight | Delta |
|---|---|---|---|
| `code_error` | `0.3500` | `0.3800` | `+0.0300` |
| `quiz_error` | `0.3000` | `0.2800` | `-0.0200` |
| `chat_confusion` | `0.2000` | `0.2000` | `0.0000` |
| `viz_hesitation` | `0.1500` | `0.1400` | `-0.0100` |

## 8. Detailed 15-Persona Evaluation Matrix (Persona Evaluation Results)

| Persona Name | Learner ID | Concept Family | Expected Severity | Actual Severity | Match |
|---|---|---|---|---|---|
| `rec_high_severity` | `learner_high_rec` | `recursion` | **high** | **high** | ✅ PASS |
| `rec_moderate_severity` | `learner_rec_mod` | `recursion` | **moderate** | **moderate** | ✅ PASS |
| `rec_low_severity` | `learner_rec_low` | `recursion` | **low** | **moderate** | ⚠️ MISMATCH |
| `rec_control_clean` | `learner_ctrl_clean` | `recursion` | **low** | **low** | ✅ PASS |
| `rec_persistent_high` | `learner_rec_persist` | `recursion` | **high** | **high** | ✅ PASS |
| `sort_high_severity` | `learner_sort_high` | `sorting` | **high** | **high** | ✅ PASS |
| `sort_moderate_severity` | `learner_sort_mod` | `sorting` | **moderate** | **moderate** | ✅ PASS |
| `sort_low_severity` | `learner_low_sort` | `sorting` | **low** | **moderate** | ⚠️ MISMATCH |
| `sort_control_clean` | `learner_sort_ctrl` | `sorting` | **low** | **low** | ✅ PASS |
| `sort_persistent_high` | `learner_sort_persist` | `sorting` | **high** | **high** | ✅ PASS |
| `ptr_high_severity` | `learner_ptr_high` | `arrays_two_pointer` | **high** | **high** | ✅ PASS |
| `ptr_moderate_severity` | `learner_mod_ptr` | `arrays_two_pointer` | **moderate** | **moderate** | ✅ PASS |
| `ptr_low_severity` | `learner_ptr_low` | `arrays_two_pointer` | **low** | **moderate** | ⚠️ MISMATCH |
| `ptr_control_clean` | `learner_ptr_ctrl` | `arrays_two_pointer` | **low** | **low** | ✅ PASS |
| `ptr_persistent_high` | `learner_ptr_persist` | `arrays_two_pointer` | **high** | **high** | ✅ PASS |