# Final Analysis — Real UCI Data

The experiment uses **99,343 real hospital encounters** from 69,990 patients after excluding 2,423 expired/hospice encounters. The target is readmission within 30 days.

## Model selection

Models were compared on a patient-grouped validation set. Each threshold maximizes F1 while requiring at least 83% validation accuracy. **Gradient Boosting** achieved the highest eligible validation F1 (0.256) with a threshold of 0.628.

## Final held-out test result

After refitting on training plus validation data, the selected model achieved accuracy 0.825, precision 0.226, recall 0.228, F1 0.227, and ROC-AUC 0.652. It identified 382 and missed 1295 30-day readmissions.

## Leading predictors

The leading held-out permutation-importance features were **number_inpatient, discharge_disposition, primary_diagnosis, time_in_hospital, num_lab_procedures**. Importance reflects model reliance, not causation.

## Limitations

These diabetic encounters are from 1999–2008. Coding practices, populations, and workflows may differ today. External validation, fairness analysis, calibration assessment, and prospective evaluation are still required.
