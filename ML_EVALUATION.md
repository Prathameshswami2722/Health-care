# ML evaluation

Run `python -m scripts.evaluate_research` with the supplied CSV and artifact. The audit reconstructs the original patient-grouped split using seeds 42 and 43, reevaluates the saved model on the 14,849 test encounters, measures a constant prevalence baseline, and writes [research_evaluation.json](reports/research_evaluation.json). It also records cohort fingerprints, subgroup results, calibration bins and 200 seeded patient-cluster bootstrap replicates.

| Held-out metric | Artifact | Comparator or interval |
|---|---:|---|
| AUROC | 0.6515 | 95% patient-cluster bootstrap 0.6363–0.6663 |
| AUPRC | 0.1954 | Constant prevalence 0.1129 |
| Brier score | 0.2225 | Training prevalence baseline 0.1002 |
| Accuracy | 82.49% | Always negative 88.71% |
| Precision | 22.64% | At stored score threshold 0.6284 |
| Sensitivity | 22.78% | At stored score threshold 0.6284 |
| Specificity | 90.09% | At stored score threshold 0.6284 |
| F1 | 0.2271 | At stored score threshold 0.6284 |

The confusion matrix contains 11,867 true negatives, 1,305 false positives, 1,295 false negatives, and 382 true positives. The original 83% constraint applies during validation. The test artifact shows ranking signal and poor absolute calibration. The research API identifies the output as an uncalibrated class score. Clinical use requires an independently designed, validated and calibrated model with an intended operating point.

Quantile calibration and subgroup summaries are in the evaluation JSON. Small groups with fewer than 100 rows or a single class are suppressed. Subgroup numbers are descriptive and lack subgroup confidence intervals. The feature drift monitor compares recent synthetic inference inputs with train-only numeric bins using total variation distance. Synthetic request distributions cannot establish clinical drift or degradation.

The original evaluation compares logistic regression, nearest neighbours, decision tree, random forest, histogram gradient boosting and a calibrated linear SVM. Current work re-evaluates the supplied winner. It does not claim independent retraining, prospective performance, decision-curve utility, external transportability, or early warning accuracy.
