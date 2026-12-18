"""Train, select, evaluate, explain, and save readmission classifiers."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_curve, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import LinearSVC
from sklearn.tree import DecisionTreeClassifier
from src.data import CATEGORICAL_FEATURES, DATA_SOURCE, FEATURES, NUMERIC_FEATURES, PATIENT_ID, TARGET, input_options, load_dataset

RANDOM_STATE = 42

def build_preprocessor():
    return ColumnTransformer([
        ("numeric", Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]), NUMERIC_FEATURES),
        ("categorical", Pipeline([("imputer", SimpleImputer(strategy="most_frequent")), ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]), CATEGORICAL_FEATURES),
    ])

def candidate_models():
    return {
        "Logistic Regression": LogisticRegression(max_iter=1500, class_weight="balanced", random_state=RANDOM_STATE),
        "KNN": KNeighborsClassifier(n_neighbors=31, weights="distance", n_jobs=-1),
        "Decision Tree": DecisionTreeClassifier(max_depth=10, min_samples_leaf=40, class_weight="balanced", random_state=RANDOM_STATE),
        "Random Forest": RandomForestClassifier(n_estimators=300, min_samples_leaf=8, class_weight="balanced_subsample", n_jobs=-1, random_state=RANDOM_STATE),
        "Gradient Boosting": HistGradientBoostingClassifier(max_iter=180, learning_rate=.07, max_leaf_nodes=31, l2_regularization=1., class_weight="balanced", random_state=RANDOM_STATE),
        "SVM": CalibratedClassifierCV(LinearSVC(C=.5, class_weight="balanced", random_state=RANDOM_STATE), method="sigmoid", cv=3),
    }

def grouped_split(frame):
    first = GroupShuffleSplit(n_splits=1, test_size=.30, random_state=RANDOM_STATE)
    train_idx, remainder_idx = next(first.split(frame, groups=frame[PATIENT_ID]))
    remainder = frame.iloc[remainder_idx]
    second = GroupShuffleSplit(n_splits=1, test_size=.50, random_state=RANDOM_STATE+1)
    val_rel, test_rel = next(second.split(remainder, groups=remainder[PATIENT_ID]))
    return frame.iloc[train_idx], remainder.iloc[val_rel], remainder.iloc[test_rel]

def best_operating_threshold(y_true, probability, minimum_accuracy=.83):
    """Maximize F1 subject to an accuracy requirement on validation data."""
    y_true = np.asarray(y_true)
    precision, recall, thresholds = precision_recall_curve(y_true, probability)
    scores = 2*precision[:-1]*recall[:-1]/np.maximum(precision[:-1]+recall[:-1], 1e-12)
    positives, negatives = float(np.sum(y_true == 1)), float(np.sum(y_true == 0))
    true_positive = recall[:-1] * positives
    predicted_positive = np.divide(true_positive, precision[:-1], out=np.zeros_like(true_positive), where=precision[:-1] > 0)
    false_positive = predicted_positive - true_positive
    accuracy = (true_positive + negatives - false_positive) / len(y_true)
    eligible = np.flatnonzero(accuracy >= minimum_accuracy)
    if not len(eligible):
        raise ValueError(f"No validation threshold satisfies accuracy >= {minimum_accuracy:.1%}")
    best = eligible[np.lexsort((recall[:-1][eligible], scores[eligible]))[-1]]
    return float(thresholds[best])

def evaluate(y_true, probability, threshold):
    probability = np.asarray(probability)
    prediction = (probability >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, prediction, labels=[0,1]).ravel()
    return {"accuracy":accuracy_score(y_true,prediction), "precision":precision_score(y_true,prediction,zero_division=0), "recall":recall_score(y_true,prediction,zero_division=0), "f1":f1_score(y_true,prediction,zero_division=0), "roc_auc":roc_auc_score(y_true,probability), "threshold":threshold, "true_negative":int(tn), "false_positive":int(fp), "false_negative":int(fn), "true_positive":int(tp)}

def write_analysis(path, validation, test, importance, metadata):
    leader = validation.iloc[0]
    path.write_text(f"""# Final Analysis — Real UCI Data

The experiment uses **{metadata['modeling_rows']:,} real hospital encounters** from {metadata['unique_patients']:,} patients after excluding {metadata['excluded_leakage_rows']:,} expired/hospice encounters. The target is readmission within 30 days.

## Model selection

Models were compared on a patient-grouped validation set. Each threshold maximizes F1 while requiring at least 83% validation accuracy. **{leader['model']}** achieved the highest eligible validation F1 ({leader['f1']:.3f}) with a threshold of {leader['threshold']:.3f}.

## Final held-out test result

After refitting on training plus validation data, the selected model achieved accuracy {test['accuracy']:.3f}, precision {test['precision']:.3f}, recall {test['recall']:.3f}, F1 {test['f1']:.3f}, and ROC-AUC {test['roc_auc']:.3f}. It identified {test['true_positive']} and missed {test['false_negative']} 30-day readmissions.

## Leading predictors

The leading held-out permutation-importance features were **{', '.join(importance.head(5)['feature'])}**. Importance reflects model reliance, not causation.

## Limitations

These diabetic encounters are from 1999–2008. Coding practices, populations, and workflows may differ today. External validation, fairness analysis, calibration assessment, and prospective evaluation are still required.
""", encoding="utf-8")

def train(data_path="data/diabetic_data.csv"):
    frame, metadata = load_dataset(data_path)
    train_set, validation_set, test_set = grouped_split(frame)
    X_train,y_train=train_set[FEATURES],train_set[TARGET]
    X_val,y_val=validation_set[FEATURES],validation_set[TARGET]
    X_test,y_test=test_set[FEATURES],test_set[TARGET]
    rows,fitted=[],{}
    for name,estimator in candidate_models().items():
        pipeline=Pipeline([("preprocessor",build_preprocessor()),("model",estimator)])
        pipeline.fit(X_train,y_train)
        probability=pipeline.predict_proba(X_val)[:,1]
        threshold=best_operating_threshold(y_val,probability)
        rows.append({"model":name,**evaluate(y_val,probability,threshold)})
        fitted[name]=pipeline
        print(f"Finished {name}",flush=True)
    comparison=pd.DataFrame(rows).sort_values(["f1","recall"],ascending=False).reset_index(drop=True)
    best_name,threshold=str(comparison.iloc[0]["model"]),float(comparison.iloc[0]["threshold"])
    combined=pd.concat([train_set,validation_set],ignore_index=True)
    best_pipeline=clone(fitted[best_name]).fit(combined[FEATURES],combined[TARGET])
    test_probability=best_pipeline.predict_proba(X_test)[:,1]
    test_metrics=evaluate(y_test,test_probability,threshold)
    reports,artifacts=Path("reports"),Path("artifacts")
    reports.mkdir(exist_ok=True); artifacts.mkdir(exist_ok=True)
    comparison.to_csv(reports/"model_comparison.csv",index=False)
    pd.DataFrame([{"model":best_name,**test_metrics}]).to_csv(reports/"final_test_metrics.csv",index=False)
    scorer=lambda est,X,y:f1_score(y,est.predict_proba(X)[:,1]>=threshold)
    perm=permutation_importance(best_pipeline,X_test,y_test,scoring=scorer,n_repeats=5,random_state=RANDOM_STATE,n_jobs=-1)
    importance=pd.DataFrame({"feature":FEATURES,"importance_mean":perm.importances_mean,"importance_std":perm.importances_std}).sort_values("importance_mean",ascending=False)
    importance.to_csv(reports/"feature_importance.csv",index=False)
    artifact={"pipeline":best_pipeline,"model_name":best_name,"threshold":threshold,"features":FEATURES,"metrics":test_metrics,"validation_metrics":comparison.iloc[0].to_dict(),"training_rows":len(combined),"test_rows":len(test_set),"data_source":DATA_SOURCE,"generated_demo_data":False,"target_definition":"Readmitted within 30 days","input_options":input_options(frame),"trained_at_utc":datetime.now(timezone.utc).isoformat(),"metadata":metadata}
    joblib.dump(artifact,artifacts/"readmission_model.joblib")
    write_analysis(reports/"final_analysis.md",comparison,test_metrics,importance,metadata)
    return best_pipeline,comparison

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--data",default="data/diabetic_data.csv"); args=parser.parse_args()
    _,results=train(args.data)
    print("\nValidation comparison:"); print(results.to_string(index=False,float_format=lambda value:f"{value:.3f}"))
    print("\nSaved final test metrics, feature importance, analysis, and deployment artifact.")
