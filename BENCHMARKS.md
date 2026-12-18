# Benchmarks

Measured on December 7, 2026 in the local client timezone. The service ran on macOS ARM64 with Python 3.13, one Uvicorn process, SQLite WAL and a local HTTP client. The database started with synthetic demo accounts and no prior patients. The benchmark script uses the actual HTTP API for authentication, starting simulation, patient submission, care coordination, analytics, telemetry and model inference. The simulation worker uses the same transaction and domain services as manual submissions.

| Measurement | Observed |
|---|---:|
| Synthetic patients | 500 |
| Scheduled simulation rounds | 3 |
| Submitted / simulated misses | 1,500 / 150 |
| Scenarios linked to a second simultaneous plan | 50 patients |
| Idempotent check-in retries accepted | 150 |
| Clinical-review alerts created during scenario, excluding missed submissions | 150 |
| Scenario elapsed time / check-ins per second | 1.22 s / 1,233 |
| In-process submission service p50 / p95 | 0.30 ms / 0.83 ms |
| Mixed HTTP traffic | 180 requests, 12 concurrent clients |
| HTTP errors | 0 |
| Mixed HTTP latency p50 / p95 / p99 | 50.2 / 130.2 / 161.9 ms |
| Telemetry batch latency p50 / p95 / p99 | 57.4 / 136.1 / 161.9 ms |
| Telemetry events accepted during mixed traffic | 600 in 0.93 s, approximately 648/s |
| Alert acknowledgement to WebSocket refresh | 1.26 s, one connection |
| Research inference latency p50 / p95 | 21.7 / 30.1 ms, ten requests |
| Peak sampled server memory | 201,552 KiB RSS, 32 samples |
| Peak sampled server CPU | 189%, where 100% represents one core |

The workflow confirmed a patient portal submission through its authenticated API, an acknowledged alert, a task assigned and completed by the coordinator, a recorded outcome, alert resolution, and audit records. The raw outputs are in [platform_benchmark.json](reports/platform_benchmark.json). Simulation throughput includes provisioning and transactions. Per-check-in service latency excludes transport. Research timing includes class score and local feature explanation generation. Percentiles above are empirical order statistics.

The synthetic generator intentionally produced alert patterns. Comparing 1,500 completed check-ins with 150 distinct alert-origin check-ins describes review candidates under the simulated queue, before adding missed-submission follow-up. It does not measure clinical sensitivity, lead time to real deterioration, false alarms against patient outcomes, staff time savings or economic benefit. Distributed queue backlog, large WebSocket fan-out and service capacity beyond this run were not measured.
