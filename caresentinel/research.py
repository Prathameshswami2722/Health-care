"""Explicitly scoped, versioned research inference for the bundled UCI model."""

import csv
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path
from time import perf_counter

from .store import Problem, allow, encode, exact_bool, rows, stamp, uid

ROOT = Path(__file__).resolve().parents[1]
MODEL = "uci-diabetes-readmission"
VERSION = "legacy-2026-10-02"
RESEARCH = {"admin", "doctor", "researcher"}


@lru_cache
def evaluation():
    try:
        return json.loads((ROOT / "reports/research_evaluation.json").read_text())
    except FileNotFoundError:
        return None


@lru_cache
def artifact():
    import joblib

    source = ROOT / "artifacts/readmission_model.joblib"
    expected = evaluation()
    if not expected or not source.exists() or hashlib.sha256(source.read_bytes()).hexdigest() != expected["artifact_sha256"]:
        raise Problem(503, "The evaluated research artifact is unavailable")
    return joblib.load(source)


def registry(db, user):
    allow(user, RESEARCH)
    return [
        {"id": MODEL, "version": VERSION, "status": "research_only" if evaluation() else "unavailable",
         "condition": "hospitalized_diabetes_cohort", "horizon_days": 30, "prediction_point": "discharge",
         "clinical_deployment": "disabled"},
        {"id": "oncology-readmission", "condition": "oncology", "status": "unavailable", "reason": "No evaluated oncology cohort is installed."},
        {"id": "heart-failure-readmission", "condition": "heart_failure", "status": "unavailable", "reason": "No evaluated heart failure cohort is installed."},
        {"id": "remote-deterioration", "status": "unavailable", "reason": "Longitudinal deterioration outcomes are unavailable."},
    ]


def performance(db, user, model):
    allow(user, RESEARCH)
    if model != MODEL or not evaluation():
        raise Problem(404, "Model evaluation unavailable")
    with (ROOT / "reports/feature_importance.csv").open(newline="") as report:
        importance = list(csv.DictReader(report))
    return {**evaluation(), "global_permutation_importance": importance}


def validate_features(request):
    report = evaluation()
    if not report:
        raise Problem(503, "Run the research model evaluation")
    features = request.get("features")
    if not isinstance(features, dict):
        raise Problem(422, "Provide encounter features as an object")
    missing = sorted(set(report["features"]) - set(features))
    if missing:
        raise Problem(422, "Missing encounter features: " + ", ".join(missing))
    if features.keys() - set(report["features"]):
        raise Problem(422, "Unknown encounter features")
    for name, bounds in report["numeric_ranges"].items():
        value = features[name]
        if type(value) not in (int, float) or not bounds["min"] <= value <= bounds["max"]:
            raise Problem(422, f"{name} is outside the historical training range")
    for name, options in report["categories"].items():
        if not isinstance(features[name], str) or features[name] not in options:
            raise Problem(422, f"{name} is outside the historical training categories")
    return features


def predict(request):
    import numpy as np
    import pandas as pd

    if (request.get("model") != MODEL or request.get("horizon_days") != 30 or
        request.get("cohort") != "hospitalized_diabetes_cohort" or request.get("prediction_point") != "discharge" or
        not exact_bool(request, "synthetic")):
        return {"status": "unsupported", "reason": "Use a synthetic, historical-cohort diabetes discharge encounter for the evaluated 30-day research model."}

    features = validate_features(request)
    model = artifact()["pipeline"]
    reference = evaluation()["reference"]
    columns = evaluation()["features"]
    generator = np.random.default_rng(421)
    # Permutation SHAP estimate relative to a single median/mode reference.
    permutations = [generator.permutation(len(columns)) for _ in range(40)]
    paths = []
    for order in permutations:
        current = reference.copy()
        paths.append(current.copy())
        for index in order:
            feature = columns[index]
            current[feature] = features[feature]
            paths.append(current.copy())
    scores = model.predict_proba(pd.DataFrame(paths, columns=columns))[:, 1].reshape(len(permutations), -1)
    contributions = np.zeros(len(columns))
    for order, deltas in zip(permutations, np.diff(scores, axis=1)):
        contributions[order] += deltas
    contributions /= len(permutations)
    return {"status": "research_only", "model": MODEL, "version": VERSION, "horizon_days": 30,
            "score": float(scores[0, -1]), "reference_score": float(scores[0, 0]),
            "score_type": "uncalibrated class score", "clinical_use": False, "synthetic": True,
            "feature_provenance": "User-supplied synthetic discharge encounter",
            "explanation_method": "Permutation SHAP approximation with 40 feature orderings and a single training median/mode reference.",
            "contributions": sorted([{"feature": name, "contribution": float(value)} for name, value in zip(columns, contributions)],
                                    key=lambda item: abs(item["contribution"]), reverse=True)}


def infer(store, user, data):
    allow(user, RESEARCH)
    started = perf_counter()
    result, error = None, None
    try:
        result = predict(data)
    except Problem as exc:
        error = exc
    elapsed = (perf_counter() - started) * 1000
    score = result.get("score") if result else None
    summary = {key: data["features"][key] for key in evaluation()["numeric_ranges"]} if score is not None else None
    with store.transaction(write=True) as db:
        db.execute("INSERT INTO inference_events VALUES(?,?,?,?,?,?,?,?,?)",
                   (uid(), user["hospital_id"], user["id"], MODEL, result["status"] if result else "rejected",
                    stamp(), elapsed, encode(summary) if summary else None, score))
    if error:
        raise error
    return {**result, "elapsed_ms": elapsed}


def monitoring(db, user):
    allow(user, RESEARCH)
    events = rows(db, """SELECT status,elapsed_ms,input_summary,score,created FROM inference_events
                        WHERE hospital_id=? AND model=? ORDER BY created DESC LIMIT 500""",
                  (user["hospital_id"], MODEL))
    results = [e for e in events if e["score"] is not None]
    drift = []
    if results and evaluation():
        import numpy as np

        profiles = [json.loads(event["input_summary"]) for event in results]
        for feature, reference in evaluation()["drift_reference"].items():
            counts = np.bincount(np.searchsorted(reference["cuts"], [p[feature] for p in profiles], side="right"),
                                 minlength=len(reference["share"])) / len(profiles)
            distance = sum(abs(float(observed) - expected) for observed, expected in zip(counts, reference["share"])) / 2
            drift.append({"feature": feature, "total_variation": distance, "sample_size": len(profiles)})
    return {"window": "Most recent 500 synthetic research requests", "requests": len(events),
            "rejected": sum(e["status"] == "rejected" for e in events), "scored": len(results),
            "mean_inference_ms": math.fsum(e["elapsed_ms"] for e in events) / len(events) if events else None,
            "numeric_feature_shift": drift, "scores": [{"score": e["score"], "created": e["created"]} for e in results]}
