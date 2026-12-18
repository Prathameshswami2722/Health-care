# Threat model

Assets include records, check-in contents, documents, notification contents, sessions, model artifacts, and audit history. Trust boundaries appear at the browser/API, authenticated tenant/patient scope, local PDF parser, and storage volume.

| Threat | Existing control | Remaining exposure |
|---|---|---|
| Cross-tenant or guessed patient ID | Session-derived tenant, assignment predicates, composite foreign keys, 404 for unavailable patient objects | SQLite lacks independent row policies. Review every new query and constrain platform process access. |
| Stolen session or automation abuse | Expiry, revocation, browser isolation, login limits and scoped APIs | MFA, identity federation, centrally managed and distributed limits are pending. |
| Cross-origin request or stored HTML | Same-origin writes, Strict cookies, CSP, text rendering, document attachment downloads | Keep reverse proxy host handling trusted and test deployed response headers and upload handling. |
| Malicious or encrypted PDF | Fixed arguments, bounded upload, extraction timeout, local parsing and attachment delivery | Add an isolated sandbox/parser worker, anti-malware scanning and encrypted storage. |
| Prompt injection in notes | Extractive retrieval uses patient-scoped matching and source passages as data. No document text is executed or sent to a model provider. | Review provenance, completeness and disclosure policies before exposing more sources. |
| Model abuse or untrusted artifact | Explicit synthetic use, feature bounds, SHA-256 verification and request limits | Artifact signing, separately managed loading, and external promotion review remain open. |
| Duplicate telemetry, check-in or concurrent action | Unique keys, revision checks and atomic transactions | A distributed implementation will need shared concurrency and idempotency mechanisms. |
| Audit tampering or host compromise | Hash chain, immutable-row triggers, restricted private volume | A privileged host process can replace state. Export periodic signed checkpoints to independent storage. |
| Simulated activity mistaken for production | Tenant-level marking, synthetic provenance on every simulated patient, vetted routes | Separate credentials and deployments remain required for any authorized real environment. |
