# CareSentinel AI

**Predict. Monitor. Intervene. Evaluate.**

CareSentinel AI is a research prototype for remote patient monitoring after discharge and between visits. A care team records diagnoses, approves monitoring plans, reviews incoming check-ins in context, follows up on missed submissions, documents actions, and measures its own response times.

The application includes a clinician command centre, a separate patient and caregiver portal, longitudinal records for oncology, heart failure, and type 2 diabetes, and a reproducible 500-patient synthetic scenario. The accompanying AI Model Laboratory exposes an evaluated historical diabetes discharge model in a separate research workflow. See [model intended use](MODEL_CARDS.md) and [limitations](LIMITATIONS.md).

## Start locally

Python 3.13 matches the bundled scikit-learn artifact. An existing project environment can be reused.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-platform.txt
python -m caresentinel.cli seed-demo
python -m uvicorn caresentinel.server:app --host 127.0.0.1 --port 8000 --no-access-log --ws-max-size 65536
```

Open [the local platform](http://127.0.0.1:8000). Use the password entered during seeding with any of the demo accounts below. For PDF text extraction, install Poppler so `pdftotext` is on the local PATH. The Docker image includes it.

| Account | Demonstration use |
|---|---|
| `demo.admin` | Command centre, users, simulation, operational analytics, audit history |
| `demo.doctor` | Registry, diagnoses, monitoring plans, alert review and resolution, document verification |
| `demo.coordinator` | Assigned follow-up and contact outcomes |
| `demo.nurse` | Assigned patient check-ins, observations, and escalation |
| `demo.patient` | Health check-ins, observations, notifications, documents, appointments |
| `demo.caregiver` | Patient portal after a scoped caregiver grant |
| `demo.researcher` | Isolated model registry, evaluation, synthetic inference and drift |

## Demonstrate the workflow

1. Sign in as `demo.admin`, open **Simulation Centre**, and start a run with 500 patients, 3 rounds, and seed 42. Check the **Command Centre** for persisted activity.
2. Sign in as `demo.doctor`. Open a priority alert, read its assessment, and inspect its patient timeline and observations. Acknowledge it, assign follow-up to the coordinator, and record the action.
3. Sign in as `demo.coordinator` and record the task outcome. Return as the doctor to record a longitudinal outcome and resolve the alert.
4. Sign in as `demo.patient`. Choose the simulated record with a pending weekly check-in and submit it. View measurements and in-app notifications.
5. In **AI Model Laboratory**, run a synthetic UCI discharge assessment and inspect its feature contributions and resulting inference metric.
6. As administrator, inspect audit events and run statistics. The simulator and [benchmark](BENCHMARKS.md) measure platform activity with synthetic records.

The [interactive API](http://127.0.0.1:8000/docs) uses the same authentication and data as the application.

## Engineering and research

- [Architecture](ARCHITECTURE.md), [database schema](DATABASE_SCHEMA.md), and [API reference](API_DOCUMENTATION.md)
- [Dataset audit](DATASET_AUDIT.md), [ML evaluation](ML_EVALUATION.md), and [model cards](MODEL_CARDS.md)
- [Clinical protocols](CLINICAL_PROTOCOLS.md), [security](SECURITY.md), and [threat model](THREAT_MODEL.md)
- [Deployment](DEPLOYMENT.md), [implementation plan](IMPLEMENTATION_PLAN.md), and [completed work](PROGRESS.md)

Run the platform integration tests with `python -m unittest discover -s tests -p test_platform.py`. Run the full suite with `python -m pytest` after installing pytest. Run the localhost load exercise on a fresh seeded database with `python -m scripts.benchmark_platform` and the same `CARESENTINEL_DEMO_PASSWORD` in your environment.

The original case study remains available in [the executed notebook](Hospital_Readmission_Prediction.ipynb) and via `streamlit run app.py` after installing `requirements.txt`. Its UCI dataset and original reports remain useful for reproducing the academic baseline.
