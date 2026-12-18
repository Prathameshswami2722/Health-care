from src.data import FEATURES, PATIENT_ID, TARGET, load_dataset


def test_real_dataset_is_loaded_and_engineered():
    frame, metadata = load_dataset("data/diabetic_data.csv")
    assert list(frame.columns) == [PATIENT_ID] + FEATURES + [TARGET]
    assert set(frame[TARGET].unique()) == {0, 1}
    assert metadata["original_rows"] == 101_766
    assert metadata["modeling_rows"] < metadata["original_rows"]
    assert frame["age"].between(0, 100).all()


def test_outcome_leakage_dispositions_are_excluded():
    frame, _ = load_dataset("data/diabetic_data.csv")
    assert not frame["discharge_disposition"].isin(["Expired", "Hospice"]).any()
