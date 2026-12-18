"""Loading and feature engineering for the UCI diabetes readmission dataset."""
from __future__ import annotations
from pathlib import Path
import re
import numpy as np
import pandas as pd

DATA_SOURCE = "UCI Diabetes 130-US Hospitals (1999-2008)"
TARGET, PATIENT_ID = "readmitted_30_days", "patient_nbr"
NUMERIC_FEATURES = ["age", "time_in_hospital", "num_lab_procedures", "num_procedures", "num_medications", "number_outpatient", "number_emergency", "number_inpatient", "number_diagnoses"]
CATEGORICAL_FEATURES = ["race", "gender", "admission_type", "admission_source", "discharge_disposition", "primary_diagnosis", "max_glu_serum", "A1Cresult", "insulin", "change", "diabetesMed"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
LEAKAGE_DISCHARGE_IDS = {11, 13, 14, 19, 20, 21}

def _age_midpoint(value):
    numbers = re.findall(r"\d+", str(value))
    return (float(numbers[0]) + float(numbers[1])) / 2 if len(numbers) >= 2 else np.nan

def _admission_type(value):
    return {1:"Emergency", 2:"Urgent", 3:"Elective", 4:"Newborn", 7:"Trauma Center"}.get(int(value), "Other / Unknown")

def _admission_source(value):
    value = int(value)
    if value == 7: return "Emergency Room"
    if value in {1,2,3}: return "Physician / Clinic Referral"
    if value in {4,5,6,10,18,19,22,25,26}: return "Transfer"
    if value in {11,12,13,14,23,24}: return "Birth / Newborn"
    return "Other / Unknown"

def _discharge_disposition(value):
    value = int(value)
    if value in {1,6,8}: return "Home"
    if value in {2,3,4,5,10,15,22,23,24,27,28,29,30}: return "Transferred to facility"
    if value == 7: return "Left against medical advice"
    if value in {9,12}: return "Still inpatient / expected return"
    return "Other / Unknown"

def _diagnosis_group(value):
    text = str(value).strip()
    if text in {"?", "nan", "None", ""}: return "Missing"
    if text.startswith(("V", "E")): return "Supplementary"
    try: code = float(text)
    except ValueError: return "Other"
    if 390 <= code < 460 or code == 785: return "Circulatory"
    if 460 <= code < 520 or code == 786: return "Respiratory"
    if 520 <= code < 580 or code == 787: return "Digestive"
    if 250 <= code < 251: return "Diabetes"
    if 800 <= code < 1000: return "Injury"
    if 710 <= code < 740: return "Musculoskeletal"
    if 580 <= code < 630 or code == 788: return "Genitourinary"
    if 140 <= code < 240: return "Neoplasms"
    return "Other"

def load_dataset(path: str | Path) -> tuple[pd.DataFrame, dict[str, int]]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found at {path}. Download UCI dataset 296 and place diabetic_data.csv there.")
    raw = pd.read_csv(path)
    required = {PATIENT_ID,"readmitted","age","race","gender","admission_type_id","admission_source_id","discharge_disposition_id","time_in_hospital","num_lab_procedures","num_procedures","num_medications","number_outpatient","number_emergency","number_inpatient","number_diagnoses","diag_1","max_glu_serum","A1Cresult","insulin","change","diabetesMed"}
    missing = sorted(required.difference(raw.columns))
    if missing: raise ValueError("Missing required UCI columns: " + ", ".join(missing))
    original_rows = len(raw)
    raw = raw[~raw["discharge_disposition_id"].isin(LEAKAGE_DISCHARGE_IDS)].copy()
    frame = pd.DataFrame(index=raw.index)
    frame[PATIENT_ID] = pd.to_numeric(raw[PATIENT_ID], errors="raise").astype("int64")
    frame["age"] = raw["age"].map(_age_midpoint)
    for column in NUMERIC_FEATURES[1:]: frame[column] = pd.to_numeric(raw[column], errors="coerce")
    frame["race"] = raw["race"].replace("?", np.nan).fillna("Unknown")
    frame["gender"] = raw["gender"].replace("Unknown/Invalid", "Unknown")
    frame["admission_type"] = raw["admission_type_id"].map(_admission_type)
    frame["admission_source"] = raw["admission_source_id"].map(_admission_source)
    frame["discharge_disposition"] = raw["discharge_disposition_id"].map(_discharge_disposition)
    frame["primary_diagnosis"] = raw["diag_1"].map(_diagnosis_group)
    for column in ["max_glu_serum", "A1Cresult"]: frame[column] = raw[column].fillna("Not tested")
    for column in ["insulin", "change", "diabetesMed"]: frame[column] = raw[column].replace("?", np.nan).fillna("Unknown")
    frame[TARGET] = (raw["readmitted"] == "<30").astype(int)
    metadata = {"original_rows": original_rows, "excluded_leakage_rows": original_rows-len(frame), "modeling_rows": len(frame), "unique_patients": frame[PATIENT_ID].nunique()}
    return frame.reset_index(drop=True), metadata

def input_options(frame):
    return {column: sorted(frame[column].dropna().astype(str).unique()) for column in CATEGORICAL_FEATURES}
