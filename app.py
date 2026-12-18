"""CareSignal: hospital readmission presentation dashboard."""
from html import escape
from pathlib import Path
import joblib
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "artifacts/readmission_model.joblib"
st.set_page_config(page_title="CareSignal · Readmission Intelligence", page_icon="✚", layout="wide")
st.markdown('''<style>
/* Use system fonts so the interface stays consistent without external downloads. */
.stApp{background:#f6f8fb;color:#203047;font-family:Arial,sans-serif}
.block-container{max-width:1240px;padding:2.8rem 2.5rem 1.5rem}
h1,h2,h3{font-family:Arial,sans-serif!important;letter-spacing:-.025em;color:#203047}
[data-testid="stVerticalBlock"]{gap:1rem}
[data-testid="stForm"]{background:white;padding:24px 26px;border:1px solid #e3e8ef;border-radius:16px;box-shadow:0 4px 20px #23344d04}
[data-testid="stMetric"]{background:white;border:1px solid #e3e8ef;border-radius:14px;padding:18px}
[data-testid="stMetricValue"]{font-weight:700;color:#203047;font-size:30px}
[data-testid="stWidgetLabel"] p{font-size:13px!important;color:#526176!important;font-weight:500}
.stButton button,.stFormSubmitButton button,.stDownloadButton button{border-radius:9px;min-height:42px;font-weight:600;font-size:13px}
.stFormSubmitButton button{background:#107d78;color:white;border:1px solid #107d78;min-height:46px}
[data-testid="stRadio"] [role="radiogroup"]{gap:6px;background:#edf1f6;padding:5px;border-radius:11px;justify-content:flex-end}
[data-testid="stRadio"] [role="radiogroup"] label{margin:0;padding:7px 13px;border-radius:8px;min-height:36px}
[data-testid="stRadio"] [role="radiogroup"] label:has(input:checked){background:white;box-shadow:0 2px 7px #263b5410}
[data-testid="stRadio"] [role="radiogroup"] label>div:first-child{display:none}
[data-testid="stRadio"] [role="radiogroup"] label p{font-size:13px;font-weight:600}
.brand{display:flex;align-items:center;gap:10px;min-height:48px}
.brand-icon{display:grid;place-items:center;width:39px;height:39px;border-radius:11px;background:#107d78;color:white;font-size:25px}
.brand-name{font-size:21px;font-weight:750;letter-spacing:-.7px}.brand-sub{font-size:10px;color:#8290a2;letter-spacing:1.8px;margin-top:2px}
.hero{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:28px 0 22px;border-top:1px solid #e3e8ef;margin-top:10px}
.hero h1{font-size:29px;font-weight:700;line-height:1.25;margin:0 0 7px;padding:0}
.muted{color:#7b8799;font-size:13px;line-height:1.65}
.badge{color:#14756d;background:#e9f5f1;border:1px solid #d5eae3;border-radius:7px;padding:7px 11px;font-size:11px;font-weight:600;white-space:nowrap}
.card-title{font-size:17px;font-weight:700;color:#203047;margin:0 0 4px}
.step{color:#6b7a8e;font-size:11px;font-weight:700;letter-spacing:1.3px;padding:12px 0 8px;border-top:1px solid #edf0f5;margin-top:5px}
.result{background:white;border:1px solid #e3e8ef;border-radius:16px;padding:27px 24px;text-align:center;box-shadow:0 4px 20px #23344d04}
.result-head{text-align:left;display:flex;align-items:center;justify-content:space-between}.result-head span{font-size:10px;background:#f0f3f8;color:#7b8799;border-radius:5px;padding:5px 8px;letter-spacing:.8px}
.gauge{width:194px;height:194px;border-radius:50%;display:grid;place-items:center;margin:32px auto 24px}
.inner{width:169px;height:169px;background:white;border-radius:50%;display:flex;flex-direction:column;align-items:center;justify-content:center}
.value{font-size:42px;font-weight:700;letter-spacing:-2px}.glabel{font-size:11px;color:#8995a6;margin-top:3px}
.pill{display:inline-block;border-radius:6px;padding:8px 13px;font-size:11px;font-weight:700;letter-spacing:.6px}
.meta{border-top:1px solid #edf0f5;margin-top:24px;padding-top:19px;font-size:12px;color:#8190a3;display:flex;justify-content:space-between;gap:8px}
.quiet-note{font-size:11px;color:#8a95a5;line-height:1.6;margin:16px 0 0}
.footer{border-top:1px solid #e3e8ef;margin-top:28px;padding:18px 0 0;font-size:11px;color:#8a95a5;display:flex;justify-content:space-between;gap:20px}
.workflow{display:flex;gap:12px;align-items:center;background:white;border:1px solid #e3e8ef;padding:16px;border-radius:12px;margin-bottom:10px}
.workflow b{background:#edf5f4;color:#107d78;padding:8px 12px;border-radius:8px;font-size:13px}.workflow strong{font-size:14px}.workflow p{margin:3px 0 0;font-size:12px;color:#7b8799}
@media(max-width:760px){.block-container{padding:2rem 1rem 1rem}.hero{align-items:flex-start}.hero h1{font-size:24px}.badge{white-space:normal}.footer{flex-direction:column;gap:6px}[data-testid="stRadio"] [role="radiogroup"]{justify-content:flex-start;flex-wrap:wrap}[data-testid="stForm"]{padding:18px}}
</style>''', unsafe_allow_html=True)

@st.cache_resource
def load_artifact(modified_at):
    return joblib.load(MODEL)

if not MODEL.exists():
    st.error("Run python train.py to train your model, then refresh this page.")
    st.stop()
artifact = load_artifact(MODEL.stat().st_mtime)
metrics = artifact.get("metrics", {})
threshold = float(artifact.get("threshold", .5))

brand_col, nav_col = st.columns([1, 1.7], vertical_alignment="center")
brand_col.markdown('<div class="brand"><div class="brand-icon">✚</div><div><div class="brand-name">CareSignal</div><div class="brand-sub">READMISSION INSIGHTS</div></div></div>', unsafe_allow_html=True)
with nav_col:
    page = st.radio("Navigation", ["Assessment", "Model performance", "Project overview"], horizontal=True, label_visibility="collapsed", key="navigation")
page_titles = {
    "Assessment": ("Patient assessment", "Enter discharge details to estimate readmission risk."),
    "Model performance": ("Model performance", "Compare the six classifiers on the held-out dataset."),
    "Project overview": ("Project overview", "The workflow behind Hospital Readmission Prediction."),
}
title, subtitle = page_titles[page]
st.markdown(f'<div class="hero"><div><h1>{title}</h1><div class="muted">{subtitle}</div></div><span class="badge">● &nbsp; Synthetic demo</span></div>', unsafe_allow_html=True)

options = artifact["input_options"]
DEFAULT = dict(age=65, time_in_hospital=5, num_lab_procedures=45, num_procedures=1,
               num_medications=15, number_outpatient=0, number_emergency=0,
               number_inpatient=0, number_diagnoses=7, race="Caucasian", gender="Female",
               admission_type="Emergency", admission_source="Emergency Room",
               discharge_disposition="Home", primary_diagnosis="Circulatory",
               max_glu_serum="Not tested", A1Cresult="Not tested", insulin="No",
               change="No", diabetesMed="Yes")
HIGH = dict(DEFAULT, age=75, time_in_hospital=10, num_lab_procedures=70,
            num_medications=26, number_emergency=2, number_inpatient=4,
            number_diagnoses=9, discharge_disposition="Transferred to facility", insulin="Steady")
LOW = dict(DEFAULT, age=45, time_in_hospital=2, num_lab_procedures=25,
           num_medications=6, number_diagnoses=3, diabetesMed="No")
for key, value in st.session_state.get("draft", DEFAULT).items():
    st.session_state.setdefault(key, value)

def load_demo(values):
    st.session_state["draft"] = values.copy()
    st.session_state.update(values)
    st.session_state.pop("result", None)

if page == "Assessment":
    left, right = st.columns([1.8, 1], gap="large")
    with left:
        with st.form("patient_form"):
            st.markdown('<div class="card-title">Patient details</div><div class="muted">All fields are required.</div>', unsafe_allow_html=True)
            patient = {}
            st.markdown('<div class="step">01 / PATIENT & ADMISSION</div>', unsafe_allow_html=True)
            a, b, c = st.columns(3)
            patient["age"] = a.number_input("Age (years)", 5, 95, step=10, key="age")
            patient["race"] = b.selectbox("Race", options["race"], key="race")
            patient["gender"] = c.selectbox("Gender", options["gender"], key="gender")
            a, b = st.columns(2)
            patient["admission_type"] = a.selectbox("Admission type", options["admission_type"], key="admission_type")
            patient["admission_source"] = b.selectbox("Admission source", options["admission_source"], key="admission_source")
            st.markdown('<div class="step">02 / HOSPITAL ENCOUNTER</div>', unsafe_allow_html=True)
            a, b, c = st.columns(3)
            patient["time_in_hospital"] = a.number_input("Time in hospital", 1, 14, key="time_in_hospital")
            patient["num_lab_procedures"] = b.number_input("Lab procedures", 0, 150, key="num_lab_procedures")
            patient["num_procedures"] = c.number_input("Other procedures", 0, 10, key="num_procedures")
            a, b, c = st.columns(3)
            patient["num_medications"] = a.number_input("Medications", 0, 100, key="num_medications")
            patient["number_diagnoses"] = b.number_input("Diagnoses", 1, 20, key="number_diagnoses")
            patient["primary_diagnosis"] = c.selectbox("Primary diagnosis", options["primary_diagnosis"], key="primary_diagnosis")
            st.markdown('<div class="step">03 / PRIOR-YEAR UTILIZATION</div>', unsafe_allow_html=True)
            a, b, c = st.columns(3)
            patient["number_inpatient"] = a.number_input("Inpatient visits", 0, 25, key="number_inpatient")
            patient["number_emergency"] = b.number_input("Emergency visits", 0, 80, key="number_emergency")
            patient["number_outpatient"] = c.number_input("Outpatient visits", 0, 50, key="number_outpatient")
            st.markdown('<div class="step">04 / DIABETES CARE & DISCHARGE</div>', unsafe_allow_html=True)
            a, b, c = st.columns(3)
            patient["A1Cresult"] = a.selectbox("A1C result", options["A1Cresult"], key="A1Cresult")
            patient["max_glu_serum"] = b.selectbox("Glucose serum", options["max_glu_serum"], key="max_glu_serum")
            patient["insulin"] = c.selectbox("Insulin", options["insulin"], key="insulin")
            a, b = st.columns(2)
            patient["change"] = a.selectbox("Medication changed", options["change"], key="change")
            patient["diabetesMed"] = b.selectbox("Diabetes medication", options["diabetesMed"], key="diabetesMed")
            patient["discharge_disposition"] = st.selectbox("Discharge destination", options["discharge_disposition"], key="discharge_disposition")
            submitted = st.form_submit_button("Calculate readmission risk  →", type="primary", width="stretch")
        if submitted:
            st.session_state["draft"] = patient.copy()
            probability = float(artifact["pipeline"].predict_proba(pd.DataFrame([patient]))[0, 1])
            st.session_state.result = {"probability": probability, "patient": patient}
    with right:
        result = st.session_state.get("result")
        if result:
            p = result["probability"]
            high = p >= threshold
            color, bg = ("#bd633a", "#fff0e7") if high else ("#087f75", "#e6f4ef")
            label = "HIGHER READMISSION RISK" if high else "LOWER READMISSION RISK"
            st.markdown(f'''<div class="result"><div class="result-head"><div class="card-title">Risk estimate</div><span>COMPLETE</span></div><div class="gauge" style="background:conic-gradient({color} {p*360:.2f}deg,#edf3f2 0deg)"><div class="inner"><div class="value" style="color:{color}">{p:.1%}</div><div class="glabel">estimated probability</div></div></div><div class="pill" style="background:{bg};color:{color}">{label}</div><div class="meta"><span>{escape(artifact['model_name'])}</span><span>Threshold {threshold:.0%}</span></div><p class="quiet-note">Last submitted profile. Recalculate after editing.</p></div>''', unsafe_allow_html=True)
            with st.expander("View assessed patient"):
                profile = result["patient"]
                st.dataframe(pd.DataFrame({"Field": [k.replace('_', ' ').title() for k in profile], "Value": [str(v) for v in profile.values()]}), hide_index=True, width="stretch")
        else:
            st.markdown(f'''<div class="result"><div class="result-head"><div class="card-title">Risk estimate</div><span>WAITING</span></div><div class="gauge" style="background:#eef2f6"><div class="inner"><div class="value" style="color:#b2bdcb">—</div><div class="glabel">no assessment yet</div></div></div><p class="muted">Complete the patient details<br>and calculate the risk.</p><div class="meta"><span>{escape(artifact['model_name'])}</span><span>Threshold {threshold:.0%}</span></div></div>''', unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown('<div class="card-title">Try a sample patient</div>', unsafe_allow_html=True)
            a, b = st.columns(2)
            a.button("Higher risk", on_click=load_demo, args=(HIGH,), width="stretch")
            b.button("Lower risk", on_click=load_demo, args=(LOW,), width="stretch")
        with st.expander("How to read the result"):
            st.write("The gauge shows the model's estimated probability of the readmission class. Values at or above the saved threshold receive the higher-risk label. A lower-risk result can still be incorrect.")

elif page == "Model performance":
    for col, title, key in zip(st.columns(4), ["Accuracy", "Precision", "Recall", "F1-score"], ["accuracy", "precision", "recall", "f1"]):
        col.metric(title, f"{metrics[key]:.1%}" if key in metrics else "—")
    st.caption(f"Selected model: {artifact['model_name']} · Final patient-grouped test set · Validation policy: accuracy ≥83%, then maximize F1")
    report = ROOT / "reports/model_comparison.csv"
    if report.exists():
        comparison = pd.read_csv(report)
        with st.container(border=True):
            st.subheader("Algorithm comparison")
            st.bar_chart(comparison.set_index("model")[["precision", "recall", "f1"]], stack=False, color=["#107d78", "#83b9b3", "#d6ad76"])
        with st.expander("View all evaluation metrics"):
            display = comparison[["model", "accuracy", "precision", "recall", "f1", "roc_auc"]].rename(columns={"model": "Algorithm", "accuracy": "Accuracy", "precision": "Precision", "recall": "Recall", "f1": "F1", "roc_auc": "ROC-AUC"})
            st.dataframe(display.style.format({k: "{:.1%}" for k in ["Accuracy", "Precision", "Recall", "F1"]}).format({"ROC-AUC": "{:.3f}"}), hide_index=True, width="stretch")
        leader = comparison.sort_values("recall", ascending=False).iloc[0]
        st.info(f"{artifact['model_name']} achieved the highest F1 among thresholds meeting the 83% validation-accuracy requirement. This improves accuracy by accepting lower recall.")
    else:
        st.info("Run python train.py to generate comparison reports.")
    report = ROOT / "reports/feature_importance.csv"
    if report.exists():
        importance = pd.read_csv(report).head(7)
        importance["feature"] = importance["feature"].str.replace("_", " ").str.title()
        with st.container(border=True):
            st.subheader("Leading predictors")
            st.bar_chart(importance.set_index("feature")["importance_mean"], horizontal=True, color="#107d78")
            st.caption("Permutation importance measures the decrease in F1 when a feature is shuffled. It does not establish causation.")

else:
    st.caption("CASE STUDY 130 · B.TECH CSE · SEMESTER V")
    a, b = st.columns(2, gap="large")
    with a:
        st.subheader("From data to prediction")
        for number, name, detail in [("01", "Understand the data", "Validate records and explore class balance."), ("02", "Prepare the features", "Split, impute, standardize, and encode."), ("03", "Compare six models", "Evaluate accuracy, precision, recall, and F1."), ("04", "Predict with the saved pipeline", "Apply the selected model to a new patient.")]:
            st.markdown(f'<div class="workflow"><b>{number}</b><div><strong>{name}</strong><p>{detail}</p></div></div>', unsafe_allow_html=True)
    with b:
        with st.container(border=True):
            st.subheader("Hospital Readmission Prediction")
            st.write("A binary classification study using patient information available at discharge.")
            st.caption(f"{artifact.get('training_rows', 0):,} development encounters · Twenty input features · Six algorithms")
            notebook = ROOT / "Hospital_Readmission_Prediction.ipynb"
            if notebook.exists():
                st.download_button("Download project notebook", notebook.read_bytes(), file_name=notebook.name, mime="application/x-ipynb+json", width="stretch")
        with st.expander("Evaluation and limitations"):
            st.write("The model uses real diabetic encounters from 130 US hospitals (1999–2008). Patients are kept in separate development and test groups. The older population and coding practices still limit modern generalization.")

st.markdown('<div class="quiet-note">Academic model using UCI hospital records from 1999–2008 · Not validated for clinical use.</div>', unsafe_allow_html=True)
st.markdown('<div class="footer"><span>CareSignal / Hospital Readmission Prediction</span><span>Case Study 130 · Semester V</span></div>', unsafe_allow_html=True)
