# Dataset audit

## Dataset present in this workspace

The CSV is the UCI Diabetes 130-US Hospitals 1999–2008 cohort. Its schema, code mapping, labels, and row count match that release. The actual oncology/Kaggle source described in the brief is absent. UCI publishes this dataset under CC BY 4.0. [UCI dataset and licence](https://archive.ics.uci.edu/dataset/296/diabetes+130-us+hospitals+for+years+1999-2008)

| Property | Observed |
|---|---|
| File | data/diabetic_data.csv |
| SHA-256 | 0689e7ec031237dc63031b938805c48377748761a3b26acab621567afa24df97 |
| Grain | 101,766 uniquely identified encounters, 71,518 patient IDs, 50 columns |
| Labels | 11,357 `<30`, 35,545 `>30`, 54,864 `NO` |
| Baseline cohort | 99,343 encounters and 69,990 patients after 2,423 excluded encounters |
| Missing or unperformed | Weight 98,569, specialty 49,949, payer 40,256, race 2,273, primary diagnosis 21, serum glucose 96,420, A1C 84,748 |
| Prediction point | Discharge, using 20 engineered encounter and prior-utilization features |

## Leakage and validity

Patient IDs group all outer splits and are excluded as predictors. The SVM calibrator currently uses row-level inner folds, so repeat patients can cross those folds. Some discharge dispositions encode death or hospice, and the original filter removes codes 11, 13, 14, 19, 20, and 21. Still-inpatient/expected-return codes 9 and 12 and ambiguous capture across hospitals warrant a fresh cohort evaluation. The original category menu uses the full dataset. Discharge disposition is only available once documented. Encounter IDs are unsuitable as calendar dates. Public rows lack usable encounter timestamps, site assignment, full censoring information, and home observations. The recorded label supports the original less-than-30-day task only. No current remote deterioration, oncology, heart failure, or type-2-specific validation follows from it.

The held-out accuracy of 82.49% is below the 88.71% all-negative accuracy from the saved confusion matrix. The model has limited recall and no prospective approval. The artifact is a trusted local joblib file, which must never be loaded from user uploads. See the new evaluation for discrimination, proper scoring, and calibration.

## Sources for future work

| Source | Population and fields | Access and appropriate use |
|---|---|---|
| [MIMIC-IV 3.1](https://physionet.org/content/mimiciv/3.1/) | Single-centre emergency/inpatient/ICU records, admissions, labs, diagnoses and hospital timestamps | Credentialed PhysioNet access and DUA. Derive a local return-to-hospital endpoint only after auditing follow-up, transfers, and competing events. |
| [MIMIC-IV-Note](https://physionet.org/content/mimic-iv-note/) | Linked deidentified discharge summaries and radiology notes | Credentialed PhysioNet access and DUA. Useful for provenance and extraction studies. Notes can include information occurring after prediction time. |
| [eICU-CRD](https://physionet.org/content/eicu-crd/) | Over 200,000 multicentre ICU stays with vitals and treatment observations | Credentialed access and DUA. ICU monitoring research requires endpoint definition and site-level missingness assessment. |
| [PhysioNet](https://physionet.org/) | Repository for clinical and physiological datasets | Licences and access vary by release. Pin a collection/version before designing a model. |
| [Synthea](https://github.com/synthetichealth/synthea) | Configurable synthetic population and FHIR export. Counts and missingness depend on generator settings | Apache-2.0 software. Use for workflow and interoperability tests. |

No credentialed cohorts were downloaded. Restricted-source cohort counts, missingness, and predictive outcomes remain unmeasured locally.
