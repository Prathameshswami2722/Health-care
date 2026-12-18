# Model cards

## UCI diabetes readmission · legacy-2026-10-02

Gradient Boosting model with a scikit-learn preprocessing pipeline. Trained on UCI hospital encounters with recorded diabetes care during 1999–2008. The model estimates a class score for the dataset's recorded less-than-30-day return label from encounter features available at discharge. Platform requests must explicitly declare the historical cohort, discharge prediction point, horizon, and synthetic input. The endpoint rejects feature values outside historical training ranges or known categories.

The platform returns an uncalibrated score, its reference score and estimated feature contributions. The explanation averages score changes over 40 seeded feature orderings relative to a feature-wise median/mode reference from training. Contributions add to the score difference for that reference and describe model reliance under the explanation assumptions. Correlation, case mix, and the baseline profile affect interpretation.

The clinical queue uses its own monitoring workflow. Model history consists of synthetic research requests and distributions with measured latency. The original saved artifact is fingerprinted against the evaluation report. Retraining in the original pipeline is manual. Changes require an explicit new evaluation and version review.

## Models currently unavailable

- Oncology readmission lacks an installed, evaluated cohort for the proposed use.
- Heart failure readmission lacks an installed, evaluated target cohort.
- Remote deterioration requires longitudinal home observations, credible outcomes, and lead-time validation.
- Seven-day and ninety-day readmission, competing-risk models, and survival analysis require source data with the corresponding follow-up and timing.

See [ML evaluation](ML_EVALUATION.md) and [dataset audit](DATASET_AUDIT.md).
