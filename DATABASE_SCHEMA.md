# Database schema

SQLite migrations in [caresentinel/migrations](caresentinel/migrations) run transactionally and record applied versions. Composite foreign keys enforce tenant consistency across patient relationships. A patient belongs to one hospital and carries a synthetic provenance flag. Access grants are scoped to the patient and a user in the same hospital. The tenant is derived from the authenticated session. Patient creation inherits the tenant's data mode.

```mermaid
erDiagram
    HOSPITALS ||--o{ USERS : employs
    HOSPITALS ||--o{ PATIENTS : registers
    USERS ||--o{ SESSIONS : owns
    USERS ||--o{ ACCESS : receives
    PATIENTS ||--o{ ACCESS : grants
    PATIENTS ||--o{ DIAGNOSES : has
    PATIENTS ||--o{ RECORDS : has
    DIAGNOSES ||--o{ PLANS : monitors
    PLANS ||--o{ CHECKINS : schedules
    CHECKINS o|--o{ OBSERVATIONS : may_produce
    PATIENTS ||--o{ OBSERVATIONS : has
    CHECKINS ||--o{ ALERTS : triggers
    ALERTS ||--o{ ALERT_EVENTS : records
    ALERTS o|--o{ TASKS : requires
    PATIENTS ||--o{ TASKS : concerns
    PATIENTS ||--o{ APPOINTMENTS : attends
    RECORDS ||--o| DISCHARGE_REVIEWS : documents
    PATIENTS ||--o{ DOCUMENTS : attaches
    USERS ||--o{ NOTIFICATIONS : receives
    HOSPITALS ||--o{ AUDIT : records
    HOSPITALS ||--o{ INFERENCE_EVENTS : evaluates
    HOSPITALS ||--o{ SIMULATION_RUNS : runs
    SIMULATION_RUNS ||--o{ SIMULATION_PATIENTS : contains
    PATIENTS ||--o{ SIMULATION_PATIENTS : identifies
```

| Group | Design |
|---|---|
| Identity | Sessions store SHA-256 token digests and expiry. Access grants record the grantor and time. |
| Longitudinal record | Diagnoses, typed journal entries, observations, documents, and appointments have author and timestamps. The timeline is a union of persisted records ordered by effective time. Departments are labels in the registry. |
| Scheduling | A plan stores immutable questionnaire and policy snapshots. A unique plan and due time identifies each check-in. The form and evaluated evidence remain linked to the version used. |
| Observations | Readings use canonical units and separate measured and received times. A tenant/patient/event key supports idempotent replay. A batch rolls back if any item is invalid. |
| Coordination | Unique check-in/category prevents duplicate open alerts for a submission. Alert revisions protect concurrent state changes. Tasks and in-app notifications share the source transaction. |
| Documents | The tenant/patient/SHA-256 tuple detects duplicates. Small originals are in the private SQLite file. Extraction and verification are separate states. |
| Audit | Separate per-tenant hash linkage. Database triggers prevent ordinary update and delete operations. |
| Research | Scoring uses the bundled read-only model and evaluation report. The database records simulation-only inference telemetry and aggregateable score data. |

Primary joins and range queries use scope, timetable, series, queue, inbox, and lookup indexes. Each write takes a short explicit SQLite write transaction where possible. Tenant-wide reporting, large simulation provisioning, and document extraction can extend lock time. Retention policies, archival, and managed deletion are documented as future work.
