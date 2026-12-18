"""Build the presentation notebook from reproducible source cells."""
from pathlib import Path
import nbformat as nbf

nb = nbf.v4.new_notebook()
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
nb.cells = [
md("""# Hospital Readmission Prediction Using Machine Learning

**Case Study 130 · B.Tech CSE · Semester V**

This notebook predicts whether a diabetic patient will be **readmitted within 30 days**. It uses the real **Diabetes 130-US Hospitals for Years 1999–2008** dataset from the UCI Machine Learning Repository.

The workflow covers data validation, cleaning, EDA, patient-grouped splitting, preprocessing, six classifiers, threshold selection, final testing, feature importance, error analysis, inference, and deployment."""),
md("""## 1. Define the problem

- **Task:** supervised binary classification.
- **Observation:** one inpatient encounter.
- **Positive class (`1`):** readmitted in less than 30 days.
- **Negative class (`0`):** readmitted after 30 days or no recorded readmission.
- **Operating requirement:** at least 83% validation accuracy, then maximize F1 among eligible thresholds.
- **Final evidence:** one untouched, patient-grouped test set."""),
code("""from pathlib import Path
import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from IPython.display import display
from sklearn.metrics import ConfusionMatrixDisplay, confusion_matrix

from src.data import (CATEGORICAL_FEATURES, DATA_SOURCE, FEATURES, NUMERIC_FEATURES,
                      PATIENT_ID, TARGET, load_dataset)
from train import build_preprocessor, candidate_models, grouped_split, train

sns.set_theme(style='whitegrid', palette='Set2')
pd.set_option('display.max_columns', None)
DATA_PATH = Path('data/diabetic_data.csv')
RANDOM_STATE = 42"""),
md("""## 2. Collect and load the data

The source contains 101,766 diabetic inpatient encounters from 130 US hospitals. The loader removes expired and hospice discharge outcomes, which cannot produce an ordinary post-discharge readmission and could leak the answer."""),
code("""df, metadata = load_dataset(DATA_PATH)
print(DATA_SOURCE)
display(pd.Series(metadata, name='value').to_frame())
print(f'Positive rate: {df[TARGET].mean():.2%}')
display(df.head())"""),
md("""## 3. Clean and understand the data

Age bands are converted to midpoints, coded hospital fields are grouped into readable categories, `?` values are treated as missing, diagnosis codes are grouped clinically, and the original three-class label is converted into a binary 30-day target."""),
code("""quality = pd.DataFrame({
    'type': df.dtypes.astype(str),
    'missing': df.isna().sum(),
    'unique': df.nunique()
})
display(quality)
display(df[NUMERIC_FEATURES].describe().T.round(2))
class_counts = df[TARGET].value_counts().sort_index().rename(index={0:'Not within 30 days',1:'Within 30 days'})
display(pd.DataFrame({'encounters':class_counts, 'percentage':(class_counts/len(df)*100).round(2)}))"""),
md("""## 4. Exploratory data analysis

The class plot shows imbalance. The remaining plots explore age, previous inpatient utilization, length of stay, and admission type. Associations in these plots do not prove causation."""),
code("""fig, axes = plt.subplots(2, 2, figsize=(13, 9))
sns.countplot(data=df, x=TARGET, hue=TARGET, legend=False, ax=axes[0,0])
axes[0,0].set(title='30-day readmission class', xlabel='Readmitted within 30 days')
sns.histplot(data=df, x='age', hue=TARGET, bins=10, element='step', stat='density', common_norm=False, ax=axes[0,1])
axes[0,1].set_title('Age distribution by class')
rates = df.groupby('number_inpatient')[TARGET].agg(['mean','count']).query('count >= 100').reset_index()
sns.barplot(data=rates, x='number_inpatient', y='mean', color='#107d78', ax=axes[1,0])
axes[1,0].set(title='Readmission rate by prior inpatient visits', ylabel='30-day rate')
rates = df.groupby('admission_type')[TARGET].mean().sort_values().reset_index()
sns.barplot(data=rates, x='admission_type', y=TARGET, color='#6aaea7', ax=axes[1,1])
axes[1,1].tick_params(axis='x', rotation=25)
axes[1,1].set(title='Readmission rate by admission type', ylabel='30-day rate')
plt.tight_layout(); plt.show()"""),
md("""## 5. Patient-grouped train, validation, and test split

All encounters belonging to one patient stay in one partition. This prevents a patient's history from appearing on both sides of the evaluation.

- **Training:** fit candidate models.
- **Validation:** select thresholds and the winning model.
- **Test:** evaluate the selected workflow once."""),
code("""train_set, validation_set, test_set = grouped_split(df)
split_summary = pd.DataFrame({
    'encounters':[len(train_set),len(validation_set),len(test_set)],
    'patients':[x[PATIENT_ID].nunique() for x in [train_set,validation_set,test_set]],
    'positive_rate':[x[TARGET].mean() for x in [train_set,validation_set,test_set]]
}, index=['Train','Validation','Test'])
display(split_summary.style.format({'positive_rate':'{:.2%}'}))
assert set(train_set[PATIENT_ID]).isdisjoint(validation_set[PATIENT_ID])
assert set(train_set[PATIENT_ID]).isdisjoint(test_set[PATIENT_ID])"""),
md("""## 6. Preprocessing pipeline

Numeric columns use median imputation and standardization. Categorical columns use most-frequent imputation and one-hot encoding. These operations live inside each model pipeline, so their learned values come only from the fitting partition."""),
code("""preprocessor = build_preprocessor()
transformed = preprocessor.fit_transform(train_set[FEATURES])
print(f'Original features: {len(FEATURES)}')
print(f'Encoded model columns: {transformed.shape[1]}')
display(pd.DataFrame({'numeric features':NUMERIC_FEATURES + ['']*(len(CATEGORICAL_FEATURES)-len(NUMERIC_FEATURES)),
                      'categorical features':CATEGORICAL_FEATURES}))"""),
md("""## 7. Define six algorithms

The study compares Logistic Regression, KNN, Decision Tree, Random Forest, histogram-based Gradient Boosting, and a calibrated linear Support Vector Machine. Class weighting is used where supported."""),
code("""models = candidate_models()
pd.DataFrame({'Algorithm':models.keys(), 'Configuration':[str(model) for model in models.values()]})"""),
md("""## 8. Train, tune the decision threshold, and compare

Each algorithm is fitted on training patients. Its validation threshold maximizes positive-class F1 while requiring at least 83% validation accuracy. The best eligible validation F1 selects the model. The winner is then refitted using training plus validation encounters and evaluated on untouched test patients. The test set is never used to choose the threshold."""),
code("""best_pipeline, comparison = train(str(DATA_PATH))
display(comparison.style.format({c:'{:.3f}' for c in ['accuracy','precision','recall','f1','roc_auc','threshold']})
        .background_gradient(subset=['precision','recall','f1','roc_auc'], cmap='YlGn'))"""),
md(r"""## 9. How the metrics are calculated

\\[
Accuracy=\frac{TP+TN}{TP+TN+FP+FN}\qquad
Precision=\frac{TP}{TP+FP}
\\]

\\[
Recall=\frac{TP}{TP+FN}\qquad
F1=\frac{2\cdot Precision\cdot Recall}{Precision+Recall}
\\]

ROC-AUC evaluates ranking across thresholds. It is not another form of accuracy."""),
code("""metric_columns = ['accuracy','precision','recall','f1']
plot_data = comparison.melt(id_vars='model', value_vars=metric_columns, var_name='metric', value_name='score')
plt.figure(figsize=(13,5))
sns.barplot(data=plot_data, x='model', y='score', hue='metric')
plt.ylim(0,1); plt.xticks(rotation=20, ha='right'); plt.title('Validation comparison at tuned thresholds')
plt.tight_layout(); plt.show()
print('Selected model:', comparison.iloc[0]['model'])"""),
md("""## 10. Final held-out test result

The following numbers come from the final patient-grouped test set. This is the result to report for the selected model."""),
code("""artifact = joblib.load('artifacts/readmission_model.joblib')
test_metrics = pd.read_csv('reports/final_test_metrics.csv')
display(test_metrics.style.format({c:'{:.3f}' for c in ['accuracy','precision','recall','f1','roc_auc','threshold']}))

probability = artifact['pipeline'].predict_proba(test_set[FEATURES])[:,1]
prediction = (probability >= artifact['threshold']).astype(int)
ConfusionMatrixDisplay.from_predictions(test_set[TARGET], prediction, labels=[0,1], cmap='Blues', colorbar=False)
plt.title(f"Final test confusion matrix — {artifact['model_name']}"); plt.show()"""),
md("""## 11. Important predictors

Permutation importance measures the decrease in test F1 when one original feature is shuffled. It describes model reliance, not clinical causation or a patient-specific explanation."""),
code("""importance = pd.read_csv('reports/feature_importance.csv')
display(importance.round(4))
top = importance.head(10).copy(); top['feature'] = top['feature'].str.replace('_',' ').str.title()
plt.figure(figsize=(9,5)); sns.barplot(data=top, x='importance_mean', y='feature', color='#107d78')
plt.title('Held-out permutation importance'); plt.xlabel('Mean decrease in F1'); plt.ylabel(''); plt.tight_layout(); plt.show()"""),
md("""## 12. Prediction-error analysis

False negatives are actual 30-day readmissions classified below the threshold. False positives are alerts for encounters without a recorded 30-day readmission."""),
code("""errors = test_set[FEATURES].copy()
errors['actual'] = test_set[TARGET].values
errors['probability'] = probability
errors['predicted'] = prediction
errors['error_type'] = np.select([
    (errors.actual==1)&(errors.predicted==0),
    (errors.actual==0)&(errors.predicted==1)
], ['False negative','False positive'], default='Correct')
display(errors.error_type.value_counts().to_frame('encounters'))
display(errors[errors.error_type!='Correct'].head(10))"""),
md("""## 13. Predict a new patient

The saved pipeline accepts raw patient fields, applies the fitted preprocessing, estimates probability, and compares it with the validation-selected threshold."""),
code("""example = pd.DataFrame([{
    'age':75, 'time_in_hospital':10, 'num_lab_procedures':70, 'num_procedures':1,
    'num_medications':26, 'number_outpatient':0, 'number_emergency':2,
    'number_inpatient':4, 'number_diagnoses':9, 'race':'Caucasian', 'gender':'Female',
    'admission_type':'Emergency', 'admission_source':'Emergency Room',
    'discharge_disposition':'Transferred to facility', 'primary_diagnosis':'Circulatory',
    'max_glu_serum':'Not tested', 'A1Cresult':'Not tested', 'insulin':'Steady',
    'change':'No', 'diabetesMed':'Yes'
}])
p = float(artifact['pipeline'].predict_proba(example)[0,1])
display(example)
print(f'30-day readmission probability: {p:.1%}')
print('Predicted class:', 'HIGHER RISK' if p >= artifact['threshold'] else 'LOWER RISK')
print(f"Decision threshold: {artifact['threshold']:.1%}")"""),
md("""## 14. Deployment and final conclusions

The complete fitted pipeline is saved at `artifacts/readmission_model.joblib`. `app.py` loads that artifact and provides the CareSignal Streamlit interface.

### Answers to the case-study questions

1. **Can readmission be predicted?** The real data contain a measurable but limited signal; use the final test F1 and ROC-AUC as evidence.
2. **Which characteristics matter most?** Refer to held-out permutation importance; prior inpatient use is the leading feature.
3. **Which model performs best?** Gradient Boosting has the highest validation F1 in this experiment.
4. **Which model identifies high-risk patients most effectively?** Compare validation recall, while considering its precision and threshold.
5. **What causes errors?** Missing clinical and social information, class imbalance, coding noise, threshold choice, and changing care patterns.
6. **How could hospitals use it?** After further validation, it could support follow-up prioritization and discharge planning.

### Limitations

- The cohort includes diabetic encounters from 1999–2008, so it may not represent current practice.
- The positive class is uncommon and difficult to predict.
- Performance has not been externally or prospectively validated.
- Model importance does not establish cause.
- The system is an academic demonstration, not a clinical device."""),
]
nb.metadata.kernelspec = {"display_name":"Python 3 (ipykernel)", "language":"python", "name":"python3"}
nb.metadata.language_info = {"name":"python", "version":"3.13"}
nbf.write(nb, Path("Hospital_Readmission_Prediction.ipynb"))
