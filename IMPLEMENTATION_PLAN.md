# Implementation plan

1. Preserve the Streamlit research workflow. Establish tenant isolation, sessions, roles, patient assignments, and longitudinal storage.
2. Connect scheduling, submissions, protocol-version snapshots, trends, review queue, and follow-up to a single persisted workflow.
3. Re-evaluate the actual diabetes artifact and expose an explicitly restricted research registry and inference endpoint. Require cohort evidence and review for any other model.
4. Exercise authenticated real-time updates, duplicate and out-of-order ingestion, then run and measure a 500-patient workflow.
5. Deliver local document verification, cited patient retrieval, and a validated FHIR mapping subset. Record unsupported resources and integrations.
6. Document deployment and measured verification. Move to PostgreSQL and managed services when production system and clinical governance requirements are available.

Clinical owners must supply and approve operating policies, emergency language, patient-specific limits, and external disclosure arrangements before clinical use. Integration access and credentialed training data are separate prerequisites.
