# CareSentinel AI architecture

The starting application is a standalone Streamlit form, executed notebook, scikit-learn training script, and saved UCI pipeline. There are no existing APIs, accounts, database migrations, or hospital records. Streamlit remains the legacy research entry point.

The platform is a Python modular monolith. Starlette and Uvicorn are already available in the workspace. The new browser client uses same-origin JSON endpoints. SQLite is the first runnable persistence target and uses foreign keys, WAL, and transactional writes. A production PostgreSQL implementation and database-enforced row policies require separate migration and verification. The local service uses patient-scoped SQL predicates and tenant-qualified foreign keys.

```mermaid
flowchart LR
  Portal[Patient and caregiver portal] --> API[Versioned API]
  Staff[Care team command centre] --> API
  Simulator[Synthetic scenario runner] --> API
  API --> Scope[Session, role and patient checks]
  Scope --> DB[(Longitudinal records)]
  Scope --> Engine[Questionnaires, trends and review policies]
  Engine --> DB
  Engine --> Events[Alert history and in-app notifications]
  Events --> DB
  DB --> Analytics[Operational analytics]
  Scope --> ML[UCI discharge research inference]
```

Readmission research and check-in evaluation have separate entry points. An omitted measurement remains omitted. The care queue uses explainable configured rules and missed-schedule events. Synthetic policies can run only on synthetic patients. The same transaction stores each submission, its evaluation, any alert, and the audit event.
