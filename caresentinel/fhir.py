"""FHIR R4 profile subset for patient-linked conditions and vital observations."""

from . import care, protocols
from .store import Problem, allow, patient, rows, string

LOINC = {"weight": "29463-7", "glucose": "2339-0", "temperature": "8310-5",
         "heart_rate": "8867-4", "spo2": "59408-5", "systolic": "8480-6",
         "diastolic": "8462-4", "respiratory_rate": "9279-1"}


def export(db, user, key):
    p = patient(db, user, key)
    reference = {"reference": f"Patient/{key}"}
    resource = {"resourceType": "Patient", "id": key, "name": [{"text": p["name"]}]}
    if p["birth_date"]:
        resource["birthDate"] = p["birth_date"]
    entries = [{"resource": resource}]
    args = (p["hospital_id"], key)
    for d in rows(db, """SELECT * FROM diagnoses WHERE hospital_id=? AND patient_id=?
                         ORDER BY created DESC LIMIT 500""", args):
        entries.append({"resource": {"resourceType": "Condition", "id": d["id"], "subject": reference,
                                     "code": {"text": d["label"]}, "recordedDate": d["created"]}})
    for o in rows(db, """SELECT * FROM observations WHERE hospital_id=? AND patient_id=?
                         ORDER BY effective DESC LIMIT 500""", args):
        if o["metric"] not in LOINC:
            continue
        entries.append({"resource": {"resourceType": "Observation", "id": o["id"], "status": "final" if o["source"] == "fhir" else "preliminary",
                                     "subject": reference, "effectiveDateTime": o["effective"],
                                     "code": {"coding": [{"system": "http://loinc.org", "code": LOINC[o["metric"]]}]},
                                     "valueQuantity": {"value": o["value"], "system": "http://unitsofmeasure.org",
                                                       "unit": o["unit"], "code": o["unit"]}}})
    return {"resourceType": "Bundle", "type": "collection", "entry": entries}


def import_observations(db, user, key, data):
    allow(user, care.WRITERS)
    p = patient(db, user, key)
    entries = data.get("entry")
    if data.get("resourceType") != "Bundle" or data.get("type") != "collection" or not isinstance(entries, list) or not 1 <= len(entries) <= 200:
        raise Problem(422, "Supply a FHIR R4 collection Bundle with 1–200 Observation entries")
    result = []
    by_code = {value: name for name, value in LOINC.items()}
    for entry in entries:
        try:
            item = entry["resource"]
            if item["resourceType"] != "Observation" or item["subject"]["reference"] != f"Patient/{key}" or item["status"] != "final":
                raise ValueError
            metric = next(by_code[c["code"]] for c in item["code"]["coding"] if c["system"] == "http://loinc.org" and c["code"] in by_code)
            quantity = item["valueQuantity"]
            if quantity["system"] != "http://unitsofmeasure.org" or quantity["code"] != protocols.UNITS[metric]:
                raise ValueError
            resource_id = string(item, "id", 64)
            if not all(c.isascii() and (c.isalnum() or c in "-.") for c in resource_id):
                raise ValueError
            measurement = {"metric": metric, "value": quantity["value"], "unit": quantity["code"],
                           "effective": item["effectiveDateTime"], "event_key": f"fhir:{resource_id}"}
        except (TypeError, KeyError, ValueError, StopIteration):
            raise Problem(422, "Unsupported FHIR Observation or patient reference") from None
        result.append(care.add_observation(db, user, p, measurement, "fhir"))
    return {"items": result}
