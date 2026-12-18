from sklearn.pipeline import Pipeline

from src.data import FEATURES, TARGET, load_dataset
from train import best_operating_threshold, build_preprocessor, candidate_models, evaluate


def test_each_candidate_can_fit_and_predict_probability():
    frame, _ = load_dataset("data/diabetic_data.csv")
    sample = frame.groupby(TARGET, group_keys=False).head(120)
    for estimator in candidate_models().values():
        pipeline = Pipeline([("preprocessor", build_preprocessor()), ("model", estimator)])
        pipeline.fit(sample[FEATURES], sample[TARGET])
        probability = pipeline.predict_proba(sample[FEATURES])[:, 1]
        metrics = evaluate(sample[TARGET], probability, 0.5)
        assert len(probability) == len(sample)
        assert 0 <= metrics["accuracy"] <= 1


def test_operating_threshold_honors_accuracy_constraint():
    actual = [0, 0, 0, 0, 1, 1]
    probability = [0.1, 0.2, 0.3, 0.4, 0.6, 0.9]
    threshold = best_operating_threshold(actual, probability, minimum_accuracy=.80)
    assert evaluate(actual, probability, threshold)["accuracy"] >= .80
