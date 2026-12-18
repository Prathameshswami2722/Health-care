# Security

Use this prototype with synthetic data. The local seed explicitly creates a synthetic hospital and accepts a user-chosen demo password. The runtime takes database location and cookie mode from the environment. Credentialed external providers are outside the supplied configuration.

- Passwords use scrypt with a random salt and constant-time digest comparison.
- Session tokens are random, stored as SHA-256 digests, and expire after eight hours. Cookies are HttpOnly and SameSite Strict. HTTPS deployment should enable the Secure flag.
- Roles are verified on protected API actions. Patient-scoped SQL checks the tenant and the current patient assignment. Composite foreign keys defend against incoherent cross-tenant references.
- Writes reject browser cross-origin traffic. The application uses fixed parameterized SQL predicates and escapes user content through DOM text operations. CSP, no-store, and anti-framing headers apply to HTTP responses.
- Login, research inference, upload and ingestion have bounded in-process limits. Multi-process or public deployments require upstream enforcement.
- Uploaded PDFs and UTF-8 text are limited to 2 MiB and never executed as web content. Download rechecks the session and serves the original as an attachment. Local PDF text parsing runs with page, time, and response limits. Original bytes remain in the private database volume.
- Writes, clinical retrieval, session changes, and workflow state transitions are audited. Audit rows are hash chained and protected by triggers. The chain's integrity depends on local disk controls and independently stored checkpoints.
- The container runs as an unprivileged user with a read-only image filesystem and dedicated state and temporary mounts. Local SQLite file permissions restrict ordinary access. Encryption at rest requires encrypted volume or host storage.

See [Threat model](THREAT_MODEL.md), [deployment](DEPLOYMENT.md), and [test coverage](PROGRESS.md).
