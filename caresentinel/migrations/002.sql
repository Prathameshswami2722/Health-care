CREATE TABLE documents (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL,
    name TEXT NOT NULL, media_type TEXT NOT NULL, sha256 TEXT NOT NULL, content BLOB NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('uploaded','extracted','verified')),
    pages TEXT, author TEXT NOT NULL, created TEXT NOT NULL, verified_by TEXT, verified_at TEXT,
    verification_note TEXT, UNIQUE(hospital_id,patient_id,sha256),
    FOREIGN KEY(hospital_id,patient_id) REFERENCES patients(hospital_id,id),
    FOREIGN KEY(hospital_id,author) REFERENCES users(hospital_id,id),
    FOREIGN KEY(hospital_id,verified_by) REFERENCES users(hospital_id,id)
);
CREATE INDEX document_patient ON documents(hospital_id,patient_id,created DESC);
CREATE TABLE inference_events (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, author TEXT NOT NULL,
    model TEXT NOT NULL, status TEXT NOT NULL, created TEXT NOT NULL, elapsed_ms REAL NOT NULL,
    input_summary TEXT, score REAL,
    FOREIGN KEY(hospital_id,author) REFERENCES users(hospital_id,id)
);
CREATE INDEX inference_scope ON inference_events(hospital_id,model,created DESC);
CREATE TABLE simulation_runs (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL REFERENCES hospitals, author TEXT NOT NULL,
    population INTEGER NOT NULL, seed INTEGER NOT NULL, rounds INTEGER NOT NULL,
    started TEXT NOT NULL, finished TEXT, status TEXT NOT NULL, stats TEXT,
    FOREIGN KEY(hospital_id,author) REFERENCES users(hospital_id,id)
);
CREATE TABLE simulation_patients (
    run_id TEXT NOT NULL REFERENCES simulation_runs, patient_id TEXT NOT NULL REFERENCES patients,
    PRIMARY KEY(run_id,patient_id)
);
CREATE UNIQUE INDEX one_active_simulation ON simulation_runs(hospital_id) WHERE status IN ('queued','running','paused');
