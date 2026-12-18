CREATE UNIQUE INDEX record_tenant_patient_key ON records(hospital_id,patient_id,id);
CREATE TABLE discharge_reviews (
    id TEXT PRIMARY KEY, hospital_id TEXT NOT NULL, patient_id TEXT NOT NULL,
    record_id TEXT NOT NULL, clinician TEXT NOT NULL, checklist TEXT NOT NULL, created TEXT NOT NULL,
    FOREIGN KEY(hospital_id,patient_id) REFERENCES patients(hospital_id,id),
    FOREIGN KEY(hospital_id,patient_id,record_id) REFERENCES records(hospital_id,patient_id,id),
    FOREIGN KEY(hospital_id,clinician) REFERENCES users(hospital_id,id)
);
CREATE INDEX discharge_review_patient ON discharge_reviews(patient_id,created DESC);
