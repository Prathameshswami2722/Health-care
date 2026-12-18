CREATE TABLE hospitals (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, synthetic INTEGER NOT NULL CHECK(synthetic IN (0,1))
);
CREATE TABLE users (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL REFERENCES hospitals,
    username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin','doctor','nurse','coordinator','patient','caregiver','researcher')),
    UNIQUE(hospital_id,id)
);
CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users ON DELETE CASCADE, expires TEXT NOT NULL
);
CREATE TABLE patients (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL REFERENCES hospitals, name TEXT NOT NULL,
    birth_date TEXT, department TEXT NOT NULL, synthetic INTEGER NOT NULL CHECK(synthetic IN (0,1)),
    created TEXT NOT NULL, UNIQUE(hospital_id,id)
);
CREATE TABLE access (
    hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL, user_id TEXT NOT NULL,
    granted_by TEXT NOT NULL, granted TEXT NOT NULL,
    PRIMARY KEY(patient_id,user_id),
    FOREIGN KEY(hospital_id,patient_id) REFERENCES patients(hospital_id,id),
    FOREIGN KEY(hospital_id,user_id) REFERENCES users(hospital_id,id),
    FOREIGN KEY(hospital_id,granted_by) REFERENCES users(hospital_id,id)
);
CREATE INDEX access_by_user ON access(hospital_id,user_id,patient_id);
CREATE INDEX patient_scope ON patients(hospital_id,department,name,id);
CREATE TABLE diagnoses (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL,
    condition TEXT NOT NULL, label TEXT NOT NULL, created TEXT NOT NULL, author TEXT NOT NULL,
    UNIQUE(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,patient_id) REFERENCES patients(hospital_id,id),
    FOREIGN KEY(hospital_id,author) REFERENCES users(hospital_id,id)
);
CREATE TABLE records (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL,
    kind TEXT NOT NULL, title TEXT NOT NULL, detail TEXT NOT NULL, effective TEXT NOT NULL,
    source TEXT NOT NULL, verification TEXT NOT NULL, author TEXT NOT NULL, created TEXT NOT NULL,
    FOREIGN KEY(hospital_id,patient_id) REFERENCES patients(hospital_id,id),
    FOREIGN KEY(hospital_id,author) REFERENCES users(hospital_id,id)
);
CREATE INDEX record_timeline ON records(hospital_id,patient_id,effective DESC);
CREATE TABLE plans (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL, diagnosis_id TEXT NOT NULL,
    questionnaire TEXT NOT NULL, protocol TEXT NOT NULL, interval_hours INTEGER NOT NULL CHECK(interval_hours > 0),
    grace_hours INTEGER NOT NULL CHECK(grace_hours > 0), next_due TEXT NOT NULL, end_at TEXT,
    status TEXT NOT NULL CHECK(status IN ('active','suspended','completed')),
    clinician TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,patient_id,diagnosis_id) REFERENCES diagnoses(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,clinician) REFERENCES users(hospital_id,id)
);
CREATE INDEX plan_due ON plans(hospital_id,status,next_due);
CREATE TABLE checkins (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL, plan_id TEXT NOT NULL,
    due TEXT NOT NULL, deadline TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('pending','missed','completed','cancelled')),
    submitted TEXT, author TEXT, answers TEXT, language TEXT, evaluation TEXT,
    UNIQUE(plan_id,due), UNIQUE(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,patient_id,plan_id) REFERENCES plans(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,author) REFERENCES users(hospital_id,id)
);
CREATE INDEX checkin_due ON checkins(hospital_id,status,deadline);
CREATE INDEX checkin_patient ON checkins(hospital_id,patient_id,plan_id,due DESC);
CREATE TABLE observations (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL, checkin_id TEXT,
    metric TEXT NOT NULL, value REAL NOT NULL, unit TEXT NOT NULL, effective TEXT NOT NULL,
    source TEXT NOT NULL, device TEXT, event_key TEXT, author TEXT NOT NULL, created TEXT NOT NULL,
    UNIQUE(hospital_id,patient_id,event_key),
    FOREIGN KEY(hospital_id,patient_id) REFERENCES patients(hospital_id,id),
    FOREIGN KEY(hospital_id,patient_id,checkin_id) REFERENCES checkins(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,author) REFERENCES users(hospital_id,id)
);
CREATE INDEX observation_series ON observations(hospital_id,patient_id,metric,effective DESC);
CREATE TABLE alerts (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL, checkin_id TEXT NOT NULL,
    plan_id TEXT NOT NULL, category TEXT NOT NULL, priority INTEGER NOT NULL CHECK(priority BETWEEN 1 AND 3),
    state TEXT NOT NULL, explanation TEXT NOT NULL, assignee TEXT NOT NULL,
    created TEXT NOT NULL, acknowledged TEXT, action_at TEXT, resolved TEXT, revision INTEGER NOT NULL DEFAULT 0,
    UNIQUE(checkin_id,category), UNIQUE(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,patient_id,plan_id) REFERENCES plans(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,patient_id,checkin_id) REFERENCES checkins(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,assignee) REFERENCES users(hospital_id,id)
);
CREATE INDEX review_queue ON alerts(hospital_id,state,priority DESC,created);
CREATE TABLE alert_events (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL, alert_id TEXT NOT NULL,
    action TEXT NOT NULL, reason TEXT NOT NULL, author TEXT, created TEXT NOT NULL,
    FOREIGN KEY(hospital_id,patient_id,alert_id) REFERENCES alerts(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,author) REFERENCES users(hospital_id,id)
);
CREATE TABLE tasks (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL, alert_id TEXT,
    title TEXT NOT NULL, assignee TEXT NOT NULL, status TEXT NOT NULL,
    created TEXT NOT NULL, completed TEXT, outcome TEXT, UNIQUE(alert_id,title),
    FOREIGN KEY(hospital_id,patient_id) REFERENCES patients(hospital_id,id),
    FOREIGN KEY(hospital_id,patient_id,alert_id) REFERENCES alerts(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,assignee) REFERENCES users(hospital_id,id)
);
CREATE TABLE appointments (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL,
    title TEXT NOT NULL, scheduled TEXT NOT NULL, status TEXT NOT NULL, notes TEXT,
    author TEXT NOT NULL, created TEXT NOT NULL,
    FOREIGN KEY(hospital_id,patient_id) REFERENCES patients(hospital_id,id),
    FOREIGN KEY(hospital_id,author) REFERENCES users(hospital_id,id)
);
CREATE TABLE notifications (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, user_id TEXT NOT NULL,
    patient_id TEXT NOT NULL, kind TEXT NOT NULL, message TEXT NOT NULL, created TEXT NOT NULL, read_at TEXT,
    FOREIGN KEY(hospital_id,user_id) REFERENCES users(hospital_id,id),
    FOREIGN KEY(hospital_id,patient_id) REFERENCES patients(hospital_id,id)
);
CREATE INDEX notification_inbox ON notifications(hospital_id,user_id,created DESC);
CREATE TABLE audit (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, hospital_id TEXT NOT NULL REFERENCES hospitals,
    user_id TEXT, patient_id TEXT, action TEXT NOT NULL, target TEXT NOT NULL,
    created TEXT NOT NULL, prior_hash TEXT NOT NULL, hash TEXT NOT NULL,
    FOREIGN KEY(hospital_id,user_id) REFERENCES users(hospital_id,id),
    FOREIGN KEY(hospital_id,patient_id) REFERENCES patients(hospital_id,id)
);
CREATE INDEX audit_scope ON audit(hospital_id,seq DESC);
CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'Audit rows are immutable'); END;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'Audit rows are immutable'); END;
