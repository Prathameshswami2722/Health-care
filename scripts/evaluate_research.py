"""Re-evaluate the supplied UCI artifact on its reproducible held-out patients."""

import hashlib
import json
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from src.data import CATEGORICAL_FEATURES, FEATURES, NUMERIC_FEATURES, PATIENT_ID, TARGET, load_dataset
from train import evaluate, grouped_split

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def report():
    data_path = ROOT / "data/diabetic_data.csv"
    artifact_path = ROOT / "artifacts/readmission_model.joblib"
    artifact = joblib.load(artifact_path)
    frame, metadata = load_dataset(data_path)
    train, validation, test = grouped_split(frame)
    model = artifact["pipeline"]
    labels = test[TARGET].to_numpy()
    started = perf_counter()
    scores = model.predict_proba(test[FEATURES])[:, 1]
    elapsed = perf_counter() - started
    threshold = artifact["threshold"]
    metrics = evaluate(labels, scores, threshold)
    metrics.update({"auprc": average_precision_score(labels, scores),
                    "brier": brier_score_loss(labels, scores),
                    "specificity": metrics["true_negative"] / sum(labels == 0),
                    "sensitivity": metrics["recall"]})
    prevalence = train[TARGET].mean()
    constant = np.full(len(labels), prevalence)
    observed, estimated = calibration_curve(labels, scores, n_bins=10, strategy="quantile")
    groups = [np.asarray(positions) for positions in test.groupby(PATIENT_ID).indices.values()]
    random = np.random.default_rng(20261207)
    estimates = []
    for _ in range(200):
        sample = np.concatenate([groups[i] for i in random.integers(0, len(groups), len(groups))])
        estimates.append((roc_auc_score(labels[sample], scores[sample]),
                          average_precision_score(labels[sample], scores[sample]),
                          brier_score_loss(labels[sample], scores[sample])))
    intervals = dict(zip(("roc_auc", "auprc", "brier"), np.quantile(estimates, [.025, .975], axis=0).T.tolist()))
    subgroups = []
    for dimension in ("gender", "race"):
        for name, index in test.groupby(dimension).indices.items():
            if len(index) < 100 or len(np.unique(labels[index])) < 2:
                continue
            subgroups.append({"dimension": dimension, "group": name, "rows": len(index),
                              "positive": int(labels[index].sum()),
                              "auroc": roc_auc_score(labels[index], scores[index]),
                              "auprc": average_precision_score(labels[index], scores[index]),
                              "brier": brier_score_loss(labels[index], scores[index])})
    numeric = {name: {"min": float(train[name].min()), "max": float(train[name].max())}
               for name in NUMERIC_FEATURES}
    categories = {name: sorted(train[name].dropna().unique().tolist()) for name in CATEGORICAL_FEATURES}
    reference = {**{name: float(train[name].median()) for name in NUMERIC_FEATURES},
                 **{name: str(train[name].mode().iloc[0]) for name in CATEGORICAL_FEATURES}}
    drift_reference = {}
    for name in NUMERIC_FEATURES:
        cuts = sorted(set(train[name].quantile([.2, .4, .6, .8]).tolist()))
        counts = np.bincount(np.searchsorted(cuts, train[name], side="right"), minlength=len(cuts) + 1)
        drift_reference[name] = {"cuts": cuts, "share": (counts / counts.sum()).tolist()}
    result = {"dataset_sha256": digest(data_path), "artifact_sha256": digest(artifact_path),
              "model": artifact["model_name"], "trained_at": artifact["trained_at_utc"], "source": artifact["data_source"],
              "features": FEATURES, "cohort": metadata, "test_rows": len(test), "test_patients": len(groups),
              "outer_split_rows": [len(train), len(validation), len(test)],
              "metrics": metrics, "cluster_bootstrap_95": intervals, "bootstrap_replicates": len(estimates),
              "baseline": {"always_negative_accuracy": float(np.mean(labels == 0)),
                           "constant_score": prevalence, "auprc": average_precision_score(labels, constant),
                           "brier": brier_score_loss(labels, constant)},
              "calibration": [{"mean_score": float(a), "observed_fraction": float(b)} for a, b in zip(estimated, observed)],
              "subgroups": subgroups, "reference": reference, "numeric_ranges": numeric,
              "categories": categories, "drift_reference": drift_reference, "batch_inference_ms": elapsed * 1000}
    (ROOT / "reports/research_evaluation.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    report()
