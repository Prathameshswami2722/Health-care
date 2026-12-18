# Limitations and remaining scope

The application is a local research prototype for synthetic demonstrations. Its verification covers representative end-to-end scenarios and scoped failure cases. Clinical use requires independent safety review, privacy arrangements, protocol governance, and external validation.

| Area | Current result and remaining work |
|---|---|
| Storage and deployment | Single-instance Starlette/SQLite with versioned migrations and Compose packaging. The Compose manifest validates. Local Docker daemon errors blocked container execution. PostgreSQL row-level security, Redis workers, external object storage, managed backups, distributed tracing, and production infrastructure remain open. |
| Clinical workflow | Patient records, scheduling, review, structured discharge checkpoints, and outcomes work. Comprehensive medication reconciliation, editable checklist templates, formal consent workflows, a central protocol approval registry, automatic timed escalation, configurable retention, and external delivery are pending. |
| Patient experience | Localized check-in questions and caregiver access are implemented. Voice, clinical translation validation, PWA/offline synchronization, and external communications require additional work. |
| Telemetry | Authenticated REST batch submission supports typed units, provenance, deduplication, and out-of-order storage. Hardware registration, MQTT, device authentication, connection monitoring, offline device replay, and automated telemetry-triggered clinical rules remain open. |
| Research | Re-evaluated historical UCI artifact, synthetic online scores, local explanations, subgroup metrics, drift proxy, and inference telemetry. Independent calibration, new models, cluster-level model validation, MLflow/Evidently, clinical deployment approval and rollback, and prediction/outcome linkage remain open. |
| Documents and retrieval | PDF/text extraction, duplicate hash, source pages, sign-off, and patient-scoped cited excerpts are available. OCR, structured clinical extraction, vector search, and generative synthesis remain open. |
| Interoperability | A narrowly validated FHIR R4 subset is available. Comprehensive validation, Synthea integration tests, mCODE profiles, live ABDM exchange, and broader resource mappings remain open. [HL7 mCODE](https://hl7.org/fhir/us/mcode/) · [ABDM implementation guide](https://nrces.in/ndhm/fhir/r4/) |
| Analytics | Recorded operational and admission metrics use database data. Follow-up capture is local only. Full CSV/PDF reporting, external outcome capture, decision curve analysis, and clinical or economic impact validation remain open. |
| Browser verification | JavaScript syntax and authenticated HTTP/WebSocket behavior were checked. The computer-use browser host was unavailable for screenshots and visual verification. |
