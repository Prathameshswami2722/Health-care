"""Clinician-recorded discharge checkpoints and linked follow-up."""

from . import care
from .store import Problem, allow, choice, encode, patient, rows, stamp, string, uid

STATUSES = {"recorded", "pending", "not_applicable"}


def list_reviews(db, user, key):
    p = patient(db, user, key)
    allow(user, care.STAFF)
    return [care.unpack(item, "checklist") for item in rows(db, """SELECT * FROM discharge_reviews
            WHERE hospital_id=? AND patient_id=? ORDER BY created DESC LIMIT 50""", (p["hospital_id"], key))]


def record_review(db, user, key, data):
    allow(user, {"doctor"})
    p = patient(db, user, key)
    status_fields = ("medication_reconciliation", "patient_education", "investigations", "caregiver_involvement")
    checklist = {field: choice(data, field, STATUSES) for field in status_fields}
    checklist.update({field: string(data, field, 2000, required=False) for field in
                      ("pending_investigations", "monitoring_requirements", "communication_preferences", "approved_instructions")})
    if checklist["investigations"] == "pending" and not checklist["pending_investigations"]:
        raise Problem(422, "Record details of the pending investigations")
    summary = string(data, "summary", 8000)
    record = care.add_record(db, user, key, {"kind": "discharge", "title": "Discharge summary",
                                            "detail": summary, "effective": data.get("effective")})
    follow_up = data.get("follow_up")
    if follow_up is not None:
        if not isinstance(follow_up, dict):
            raise Problem(422, "follow_up must be an appointment object")
        appointment = care.appointment(db, user, {**follow_up, "patient_id": key})
        checklist["appointment_id"] = appointment["id"]
    if checklist["approved_instructions"]:
        instruction = care.add_record(db, user, key, {"kind": "care_instruction", "title": "Discharge instructions",
                                                       "detail": checklist["approved_instructions"]})
        checklist["instruction_id"] = instruction["id"]
    review = uid()
    db.execute("INSERT INTO discharge_reviews VALUES(?,?,?,?,?,?,?)",
               (review, p["hospital_id"], key, record["id"], user["id"], encode(checklist), stamp()))
    care.event(db, user, "discharge.checklist_recorded", review, key)
    return {"id": review, "record_id": record["id"], "checklist": checklist}
