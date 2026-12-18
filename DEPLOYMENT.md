# Deployment

## Local service

Use Python 3.13 and `requirements-platform.txt`. For local text extraction from PDF, install Poppler. Start and seed as described in [README](README.md). The application binds to loopback in the examples and stores data in `.caresentinel/platform.db` by default.

## Docker Compose

```sh
docker compose up --build -d
docker compose exec platform python -m caresentinel.cli seed-demo
docker compose ps
```

The seed command prompts for a password. Open [the local platform](http://127.0.0.1:8000). The volume persists across container restarts and startup applies versioned migrations. The image includes Poppler and the pinned research artifact without copying the historical encounter CSV into the container. `docker compose config --quiet` validates the manifest.

- `GET /health` checks the process. `GET /ready` verifies database availability and reports whether the research evaluation is present.
- Use one Uvicorn process because the scheduler and local request limits are process-local.
- Inspect operator logs with `docker compose logs platform`. Uvicorn access logs are disabled in the container command to avoid retaining request paths with identifiers.
- Apply migrations manually with `python -m caresentinel.cli migrate` when needed.
- For HTTPS behind a reverse proxy, preserve the incoming Host in upstream traffic, proxy WebSocket upgrades, enable `CARESENTINEL_SECURE_COOKIE=1`, and restrict direct server access.
- [CI configuration](.github/workflows/verify.yml) runs the Python suite, JavaScript syntax checks, and Compose validation.

## Backup and restore

Use SQLite's online backup API or a quiesced service snapshot. Copying only the live main file can miss WAL state. The example creates a consistent local backup and checks its integrity.

```python
import sqlite3

with sqlite3.connect(".caresentinel/platform.db") as source:
    with sqlite3.connect("platform-backup.db") as target:
        source.backup(target)
        assert target.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
```

For restoration, stop the service and restore the backup into a **new directory or volume**, run migrations and verify the tenant and record counts before redirecting the service. Handle backups as sensitive copies and restrict filesystem access.

## Legacy Streamlit research app

Run `streamlit run app.py` with the original `requirements.txt`. Keep its saved artifact, existing reports, notebook, and `src/` paths intact for a hosted research demonstration.
