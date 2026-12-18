# API documentation

Browse `/docs` to execute calls in the current session and `/openapi.json` for the route inventory. API paths use `/api/v1`. The API accepts JSON objects and returns JSON unless downloading an original document. Error objects contain `error` and `request_id`. The same request ID appears in the response header. The docs list operations and path parameters. Detailed request fields are summarized below.

| Workflow | Routes and payload |
|---|---|
| Sessions | POST `/auth/login` with `username`, `password`. Use the session cookie on subsequent requests. GET `/auth/me` shows current identity and POST `/auth/logout` revokes it. |
| Registry | GET/POST `/patients`. Registration requires `name` and `department` and accepts `birth_date`. GET `/patients/{id}/timeline` reads combined events. POST `/patients/{id}/access` takes `user_id` and `operation` of `grant` or `revoke`. |
| Clinical record | POST `/patients/{id}/diagnoses` with `condition` and `label`. POST `/patients/{id}/records` with `kind`, `title`, `detail` and optional `effective`. |
| Discharge | GET/POST `/patients/{id}/discharges`. POST records a clinician-authored summary, required checklist statuses, optional approved care instructions and one follow-up appointment in the same transaction. |
| Monitoring | POST `/monitoring-plans` with `patient_id`, `diagnosis_id`, `mode`, optional `start`, `end`, `interval_hours`, `grace_hours`, `extra_question`, and `limits`. GET `/patients/{id}/check-ins` returns the applicable questionnaire snapshot. POST `/check-ins/{id}/submit` takes an `answers` object keyed by question ID and optional language `en`, `hi`, or `mr`. |
| Queue | GET `/alerts` with optional `state=all` or `state=resolved`. GET `/alerts/{id}` includes evidence and events. POST `/alerts/{id}/transition` takes `action`, `revision`, and `reason`. Reassignment and override also require `assignee` or `priority`. |
| Coordination | POST `/clinical-tasks` with `patient_id`, `title`, `assignee`, and optional `alert_id`. POST `/clinical-tasks/{id}/complete` with `status` and `outcome`. POST `/appointments` with `patient_id`, `title`, and `scheduled`. |
| Measurements | POST `/telemetry/ingest` with `patient_id`, optional `source`, and up to 200 `measurements`. Each has `metric`, numeric `value`, `unit`, optional `effective`, `event_key`, and `device`. Use timezone-bearing ISO 8601 timestamps. |
| Documents | POST `/documents/upload` with `patient_id`, `name`, `media_type`, and base64 `content`. POST `/documents/{id}/extract`, then POST `/documents/{id}/verify` with `notes`. GET `/documents/{id}/download` rechecks permission. |
| Assistant | POST `/clinical-assistant/query` with `patient_id` and `question`. Results are source excerpts with resource identifiers and document page numbers. |
| FHIR | GET `/fhir/patients/{id}/export`. POST `/fhir/patients/{id}/observations` accepts a collection Bundle of final Observations for the specified Patient reference with supported LOINC and UCUM codes. |
| Analytics | GET `/analytics/overview` and `/analytics/readmissions`. Filters include `department`, `condition`, `clinician`, `monitoring`, inclusive `from` and exclusive `to`. List endpoints generally use `limit` and `offset`. |
| Research | GET `/models`, `/models/{id}/performance`, and `/model-monitoring`. POST `/risk-assessments` with `model`, `cohort`, `horizon_days`, `prediction_point`, `synthetic`, and `features`. The performance endpoint supplies training ranges and a synthetic reference. |
| Simulation | POST `/simulations` with `population`, `seed`, and `rounds`. GET `/simulations` lists run status. PATCH `/simulations/{id}` accepts `status` of `paused`, `running`, or `cancelled` when the current state allows it. |

The authenticated WebSocket at `/api/v1/live` sends a `ready` revision then `refresh` messages when scoped data changes. Clients read the corresponding endpoints after a refresh. Normal write operations enforce same-origin requests, scoped roles, and transactional persistence. Retries of identical completed check-ins return the existing submission. A changed payload for that schedule, or a stale alert revision, returns HTTP 409.
