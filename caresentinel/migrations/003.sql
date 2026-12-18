CREATE INDEX plan_patient_status ON plans(patient_id,status);
CREATE INDEX record_patient_kind_time ON records(patient_id,kind,effective DESC,created DESC);
CREATE INDEX diagnosis_patient_condition ON diagnoses(patient_id,condition);
CREATE INDEX alert_plan_cooldown ON alerts(plan_id,category,created DESC) WHERE state!='resolved';
CREATE INDEX alert_patient ON alerts(patient_id,state,created);
CREATE INDEX task_patient ON tasks(patient_id,status,created);
CREATE INDEX notification_patient ON notifications(patient_id,user_id);
CREATE INDEX checkin_cohort_due ON checkins(patient_id,due,status);
