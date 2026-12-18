"""Patient registry and transactional monitoring and care workflows."""

import json
from datetime import datetime, timedelta, timezone

from . import protocols as rules
from .store import (
    STAFF, ROLES, Problem, allow, audit, birth_date, choice, create_user, encode, instant,
    integer, patient, row, rows, scope, scoped_record, stamp, string, uid,
)

WRITERS = {"doctor", "nurse", "coordinator"}
READERS = STAFF | {"patient", "caregiver"}
RECORD_TYPES = {"history", "encounter", "admission", "discharge", "medication", "allergy", "lab",
                "procedure", "treatment", "clinical_note", "outcome", "care_instruction", "communication"}
PATIENT_RECORD_TYPES = {"care_instruction", "medication", "discharge", "allergy"}
OPEN_ALERTS = ("new", "assigned", "acknowledged", "under_review", "action_recorded", "escalated", "reopened")


def event(db, user, action, target, patient_id=None):
    audit(db, user["hospital_id"], user["id"], action, target, patient_id)


def add_user(db, user, data):
    allow(user, {"admin"})
    result = create_user(db, user["hospital_id"], string(data, "username", 120).lower(),
                         string(data, "password", 250), choice(data, "role", ROLES))
    event(db, user, "user.created", result["id"])
    return result


def add_patient(db, user, data):
    allow(user, {"admin", "doctor"})
    hospital, key, now = user["hospital_id"], uid(), stamp()
    db.execute("INSERT INTO patients VALUES(?,?,?,?,?,?,?)",
               (key, hospital, string(data, "name", 120), birth_date(data),
                string(data, "department", 80), user["synthetic"], now))
    if user["role"] == "doctor":
        db.execute("INSERT INTO access VALUES(?,?,?,?,?)", (hospital, key, user["id"], user["id"], now))
    event(db, user, "patient.created", key, key)
    return patient(db, user, key)


def access_change(db, user, key, data):
    allow(user, {"admin", "doctor", "patient"})
    patient(db, user, key)
    member = string(data, "user_id", 64)
    target = row(db, "SELECT id,role FROM users WHERE hospital_id=? AND id=?", (user["hospital_id"], member))
    operation = choice(data, "operation", {"grant", "revoke"})
    roles = {"caregiver"} if user["role"] == "patient" else ROLES - {"admin", "researcher"}
    if not target or target["role"] not in roles:
        raise Problem(404, "Eligible user not found")
    if operation == "grant":
        db.execute("INSERT INTO access VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING",
                   (user["hospital_id"], key, member, user["id"], stamp()))
    else:
        db.execute("DELETE FROM access WHERE hospital_id=? AND patient_id=? AND user_id=?",
                   (user["hospital_id"], key, member))
    event(db, user, f"access.{operation}", member, key)
    return {"user_id": member, "operation": operation}


def directory(db, user):
    allow(user, {"admin", "doctor", "patient"})
    roles = ("caregiver",) if user["role"] == "patient" else ("doctor", "nurse", "coordinator", "patient", "caregiver", "researcher", "admin")
    marks = ",".join("?" for _ in roles)
    return rows(db, f"SELECT id,username,role FROM users WHERE hospital_id=? AND role IN ({marks}) ORDER BY username",
                (user["hospital_id"], *roles))


def add_diagnosis(db, user, key, data):
    allow(user, {"doctor"})
    p = patient(db, user, key)
    condition = choice(data, "condition", rules.CONDITIONS)
    diagnosis, now = uid(), stamp()
    db.execute("INSERT INTO diagnoses VALUES(?,?,?,?,?,?,?)",
               (diagnosis, p["hospital_id"], key, condition, string(data, "label", 120), now, user["id"]))
    event(db, user, "diagnosis.recorded", diagnosis, key)
    return row(db, "SELECT * FROM diagnoses WHERE id=?", (diagnosis,))


def patient_filters(user, data):
    predicate, parameters = scope(user)
    if term := string(data, "search", 100, required=False):
        predicate += " AND (instr(lower(p.name),lower(?))>0 OR p.id=?)"
        parameters.extend((term, term))
    if department := string(data, "department", 80, required=False):
        predicate += " AND p.department=?"
        parameters.append(department)
    if condition := string(data, "condition", 50, required=False):
        predicate += " AND EXISTS(SELECT 1 FROM diagnoses d WHERE d.patient_id=p.id AND d.condition=?)"
        parameters.append(condition)
    if clinician := string(data, "clinician", 64, required=False):
        predicate += " AND EXISTS(SELECT 1 FROM access a JOIN users u ON u.id=a.user_id WHERE a.patient_id=p.id AND u.id=? AND u.role='doctor')"
        parameters.append(clinician)
    if monitoring := string(data, "monitoring", 30, required=False):
        if monitoring not in {"active", "inactive"}:
            raise Problem(422, "Invalid monitoring filter")
        operator = "EXISTS" if monitoring == "active" else "NOT EXISTS"
        predicate += f" AND {operator}(SELECT 1 FROM plans m WHERE m.patient_id=p.id AND m.status='active')"
    return predicate, parameters


def patient_list(db, user, data):
    allow(user, READERS)
    predicate, parameters = patient_filters(user, data)
    limit, offset = page(data)
    order = choice(data, "order", {"name", "newest"}) if "order" in data else "name"
    by = "p.name COLLATE NOCASE,p.id" if order == "name" else "p.created DESC,p.id"
    return {"items": rows(db, f"SELECT p.* FROM patients p WHERE {predicate} ORDER BY {by} LIMIT ? OFFSET ?",
                          (*parameters, limit, offset)),
            "total": row(db, f"SELECT count(*) AS count FROM patients p WHERE {predicate}", parameters)["count"]}


def page(data):
    try:
        return min(100, max(1, int(data.get("limit", "50")))), min(100000, max(0, int(data.get("offset", "0"))))
    except (ValueError, TypeError):
        raise Problem(422, "Invalid pagination") from None


def patient_detail(db, user, key):
    allow(user, READERS)
    p = patient(db, user, key)
    args = (p["hospital_id"], key)
    return {**p, "diagnoses": rows(db, "SELECT * FROM diagnoses WHERE hospital_id=? AND patient_id=? ORDER BY created DESC", args),
            "care_team": rows(db, """SELECT u.id,u.username,u.role FROM access a JOIN users u ON u.id=a.user_id
                                WHERE a.hospital_id=? AND a.patient_id=? AND u.role IN ('doctor','nurse','coordinator')""", args)}


def add_record(db, user, key, data):
    allow(user, WRITERS)
    p = patient(db, user, key)
    kind = choice(data, "kind", RECORD_TYPES)
    if kind in {"admission", "discharge", "medication", "care_instruction", "allergy"}:
        allow(user, {"doctor"})
    now, record = stamp(), uid()
    effective = stamp(instant(data["effective"], "effective")) if data.get("effective") is not None else now
    db.execute("INSERT INTO records VALUES(?,?,?,?,?,?,?,?,?,?,?)",
               (record, p["hospital_id"], key, kind, string(data, "title", 140),
                string(data, "detail", 8000), effective, "clinical_entry", "recorded", user["id"], now))
    event(db, user, f"record.{kind}", record, key)
    return row(db, "SELECT * FROM records WHERE id=?", (record,))


def timeline(db, user, key, data):
    p = patient(db, user, key)
    args = (p["hospital_id"], key)
    limits = page(data)
    sql = """SELECT id,kind,title,effective,detail,source,verification,author FROM records
             WHERE hospital_id=? AND patient_id=?"""
    statement = [sql]
    parameters = list(args)
    if user["role"] not in STAFF:
        marks = ",".join("?" for _ in PATIENT_RECORD_TYPES)
        statement[0] += f" AND kind IN ({marks})"
        parameters.extend(sorted(PATIENT_RECORD_TYPES))
    statement += [
        """SELECT id,'diagnosis',label,created,condition,'clinical_entry','recorded',author FROM diagnoses WHERE hospital_id=? AND patient_id=?""",
        """SELECT id,'observation',metric,effective,CAST(value AS TEXT) || ' ' || unit,source,'reported',author FROM observations WHERE hospital_id=? AND patient_id=?""",
        """SELECT id,'checkin','Health check-in',COALESCE(submitted,due),status,'monitoring',NULL,author FROM checkins WHERE hospital_id=? AND patient_id=?""",
        """SELECT id,'appointment',title,scheduled,status,'clinical_entry',NULL,author FROM appointments WHERE hospital_id=? AND patient_id=?""",
    ]
    parameters.extend(args * 4)
    if user["role"] in STAFF:
        statement.append("""SELECT id,'alert',category,created,explanation,'monitoring',state,assignee FROM alerts WHERE hospital_id=? AND patient_id=?""")
        parameters.extend(args)
    return rows(db, " UNION ALL ".join(statement) + " ORDER BY effective DESC,id DESC LIMIT ? OFFSET ?", (*parameters, *limits))


def create_plan(db, user, data, now=None):
    allow(user, {"doctor"})
    p = patient(db, user, string(data, "patient_id", 64))
    diagnosis = scoped_record(db, user, "diagnoses", string(data, "diagnosis_id", 64))
    if diagnosis["patient_id"] != p["id"]:
        raise Problem(404, "Diagnosis does not belong to this patient")
    condition = diagnosis["condition"]
    template = rules.snapshot(condition, string(data, "extra_question", 220, required=False))
    now = now or datetime.now(timezone.utc)
    start = instant(data["start"], "start") if data.get("start") is not None else now
    end = instant(data["end"], "end") if data.get("end") is not None else None
    if start < now - timedelta(days=31) or (end and end < start):
        raise Problem(422, "Monitoring dates are inconsistent")
    interval = integer(data, "interval_hours", 1, 24 * 90, 24)
    grace = integer(data, "grace_hours", 1, interval, min(12, interval))
    mode = choice(data, "mode", {"patient_request", "synthetic"})
    limits = data.get("limits", [])
    if not isinstance(limits, list) or len(limits) > 10:
        raise Problem(422, "limits must contain at most ten clinician-configured rules")
    metrics = {q["id"]: q["unit"] for q in template["questions"] if q["type"] == "number"}
    validated = []
    for item in limits:
        if not isinstance(item, dict):
            raise Problem(422, "Invalid monitoring limit")
        metric = choice(item, "metric", metrics)
        value, _ = rules.measurement(metric, item.get("value"), metrics[metric])
        source = string(item, "source", 500)
        if not source.startswith("https://"):
            raise Problem(422, "Record an HTTPS clinical reference for the limit")
        validated.append({"id": uid(), "metric": metric, "value": value, "source": source,
                          "reason": string(item, "reason", 500),
                          "operator": choice(item, "operator", {"above", "below"})})
    policy = rules.policy(condition, user["id"], stamp(now), p["synthetic"], mode, validated)
    key = uid()
    db.execute("INSERT INTO plans VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (key, p["hospital_id"], p["id"], diagnosis["id"], encode(template), encode(policy),
                interval, grace, stamp(start), stamp(end) if end else None, "active", user["id"], stamp(now)))
    audit(db, p["hospital_id"], user["id"], "plan.approved", key, p["id"], stamp(now))
    if start <= now:
        schedule_plan(db, scoped_record(db, user, "plans", key), now)
    return unpack(scoped_record(db, user, "plans", key), "questionnaire", "protocol")


def unpack(record, *keys):
    return {**record, **{key: json.loads(record[key]) if record[key] is not None else None for key in keys}}


def list_plans(db, user, key):
    p = patient(db, user, key)
    result = []
    for plan in rows(db, "SELECT * FROM plans WHERE hospital_id=? AND patient_id=? ORDER BY created DESC LIMIT 100",
                     (p["hospital_id"], key)):
        plan = unpack(plan, "questionnaire", "protocol")
        if user["role"] not in STAFF:
            plan.pop("protocol")
        result.append(plan)
    return result


def change_plan(db, user, key, data):
    allow(user, {"doctor"})
    plan = scoped_record(db, user, "plans", key)
    status = choice(data, "status", {"active", "suspended", "completed"})
    if plan["status"] == "completed" or (status == "active" and plan["end_at"] and plan["end_at"] < stamp()):
        raise Problem(409, "This monitoring plan cannot be reactivated")
    next_due = max(plan["next_due"], stamp()) if status == "active" and plan["status"] == "suspended" else plan["next_due"]
    db.execute("UPDATE plans SET status=?,next_due=? WHERE id=?", (status, next_due, key))
    if status != "active":
        db.execute("UPDATE checkins SET status='cancelled' WHERE plan_id=? AND status='pending'", (key,))
    event(db, user, f"plan.{status}", key, plan["patient_id"])
    return {"id": key, "status": status}


def schedule_plan(db, plan, now):
    due = instant(plan["next_due"], "due")
    end = instant(plan["end_at"], "end") if plan["end_at"] else None
    for _ in range(48):
        if due > now or (end and due > end):
            break
        key = uid()
        deadline = due + timedelta(hours=plan["grace_hours"])
        db.execute("""INSERT INTO checkins(id,hospital_id,patient_id,plan_id,due,deadline,status)
                   VALUES(?,?,?,?,?,?,'pending') ON CONFLICT(plan_id,due) DO NOTHING""",
                   (key, plan["hospital_id"], plan["patient_id"], plan["id"], stamp(due), stamp(deadline)))
        due += timedelta(hours=plan["interval_hours"])
    status = "completed" if end and due > end and now >= end else plan["status"]
    db.execute("UPDATE plans SET next_due=?, status=? WHERE id=?", (stamp(due), status, plan["id"]))


def notify(db, hospital, person, patient_id, kind, message, when):
    db.execute("INSERT INTO notifications VALUES(?,?,?,?,?,?,?,NULL)",
               (uid(), hospital, person, patient_id, kind, message, when))


def raise_alert(db, checkin, plan, category, priority, explanation, when):
    hospital, patient_id, clinician = plan["hospital_id"], plan["patient_id"], plan["clinician"]
    previous = row(db, """SELECT id FROM alerts WHERE plan_id=? AND category=? AND state!='resolved'
                         AND created>=? ORDER BY created DESC LIMIT 1""",
                   (plan["id"], category, stamp(instant(when, "created") - timedelta(hours=plan["interval_hours"]))))
    if previous:
        alert_event(db, previous["id"], hospital, patient_id, None, "related_submission", checkin["id"], when)
        return previous["id"]
    key = uid()
    db.execute("""INSERT INTO alerts(id,hospital_id,patient_id,checkin_id,plan_id,category,priority,state,explanation,assignee,created)
               VALUES(?,?,?,?,?,?,?,'assigned',?,?,?)""",
               (key, hospital, patient_id, checkin["id"], plan["id"], category, priority, explanation, clinician, when))
    alert_event(db, key, hospital, patient_id, None, "assigned", explanation, when)
    notify(db, hospital, clinician, patient_id, "alert", explanation, when)
    audit(db, hospital, None, "alert.created", key, patient_id, when)
    return key


def alert_event(db, key, hospital, patient_id, author, action, reason, when):
    db.execute("INSERT INTO alert_events VALUES(?,?,?,?,?,?,?,?)",
               (uid(), hospital, patient_id, key, action, reason, author, when))


def assigned_coordinator(db, hospital, patient_id):
    return row(db, """SELECT u.id FROM access a JOIN users u ON u.id=a.user_id WHERE a.hospital_id=?
                    AND a.patient_id=? AND u.role IN ('coordinator','nurse') ORDER BY u.role,u.id LIMIT 1""",
               (hospital, patient_id))


def process_schedules(db, now=None, hospital=None, run_id=None):
    now = now or datetime.now(timezone.utc)
    when = stamp(now)
    filter_hospital = " AND hospital_id=?" if hospital else ""
    args = (when, hospital) if hospital else (when,)
    if run_id:
        filter_hospital += " AND patient_id IN (SELECT patient_id FROM simulation_patients WHERE run_id=?)"
        args = (*args, run_id)
    else:
        filter_hospital += """ AND patient_id NOT IN (SELECT m.patient_id FROM simulation_patients m
          JOIN simulation_runs s ON s.id=m.run_id WHERE s.status IN ('queued','running','paused'))"""
    for plan in rows(db, "SELECT * FROM plans WHERE status='active' AND next_due<=?" + filter_hospital +
                     " ORDER BY next_due LIMIT 2000", args):
        schedule_plan(db, plan, now)
    missed = rows(db, "SELECT * FROM checkins WHERE status='pending' AND deadline<=?" + filter_hospital +
                  " ORDER BY deadline LIMIT 5000", args)
    for checkin in missed:
        key, h, p = checkin["id"], checkin["hospital_id"], checkin["patient_id"]
        plan = row(db, "SELECT * FROM plans WHERE id=?", (checkin["plan_id"],))
        db.execute("UPDATE checkins SET status='missed' WHERE id=?", (key,))
        issue = raise_alert(db, checkin, plan, "missed_submission", 1, "The scheduled submission was missed.", when)
        coordinator = assigned_coordinator(db, h, p)
        assignee = coordinator["id"] if coordinator else plan["clinician"]
        task = task_insert(db, h, p, issue, "Follow up on missed check-in", assignee, when)
        if task:
            notify(db, h, assignee, p, "task", "Follow up on a missed check-in.", when)
        for recipient in rows(db, """SELECT u.id FROM access a JOIN users u ON a.user_id=u.id
                                     WHERE a.patient_id=? AND u.role IN ('patient','caregiver')""", (p,)):
            notify(db, h, recipient["id"], p, "reminder", "A scheduled check-in was missed. Contact your care team if you need help.", when)
        audit(db, h, None, "checkin.missed", key, p, when)
    return len(missed)


def checkin_list(db, user, key, data):
    p = patient(db, user, key)
    result = rows(db, """SELECT c.*,m.questionnaire FROM checkins c JOIN plans m ON m.id=c.plan_id
                         WHERE c.hospital_id=? AND c.patient_id=?
                         ORDER BY CASE WHEN c.status='pending' THEN 0 ELSE 1 END,c.due DESC LIMIT ? OFFSET ?""",
                  (p["hospital_id"], key, *page(data)))
    for index, item in enumerate(result):
        if user["role"] not in STAFF:
            item.pop("evaluation")
        else:
            item = unpack(item, "evaluation")
        result[index] = unpack(item, "questionnaire", "answers")
    return result


def add_observation(db, user, p, data, source, checkin=None, now=None):
    metric = choice(data, "metric", rules.UNITS)
    value, unit = rules.measurement(metric, data.get("value"), string(data, "unit", 30))
    now = now or datetime.now(timezone.utc)
    effective = instant(data["effective"], "effective") if data.get("effective") is not None else now
    if effective > now + timedelta(minutes=5):
        raise Problem(422, "Measurement timestamp is in the future")
    key, when = uid(), stamp(now)
    event_key = string(data, "event_key", 100, required=False)
    device = string(data, "device", 100, required=False)
    if event_key:
        prior = row(db, "SELECT * FROM observations WHERE hospital_id=? AND patient_id=? AND event_key=?",
                    (p["hospital_id"], p["id"], event_key))
        if prior:
            differs = prior["metric"] != metric or prior["value"] != value or prior["unit"] != unit
            differs = differs or prior["device"] != device or prior["source"] != source
            if differs or (data.get("effective") is not None and prior["effective"] != stamp(effective)):
                raise Problem(409, "Event key was previously used with different content")
            return {**prior, "duplicate": True}
    db.execute("INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (key, p["hospital_id"], p["id"], checkin, metric, value, unit, stamp(effective), source,
                device, event_key, user["id"], when))
    audit(db, p["hospital_id"], user["id"], "observation.recorded", key, p["id"], when)
    return row(db, "SELECT * FROM observations WHERE id=?", (key,))


def submit_checkin(db, user, key, data, now=None, synthetic=False):
    allow(user, {"patient", "caregiver", "nurse", "coordinator", "doctor"})
    checkin = scoped_record(db, user, "checkins", key)
    p = patient(db, user, checkin["patient_id"])
    plan = scoped_record(db, user, "plans", checkin["plan_id"])
    template, protocol = json.loads(plan["questionnaire"]), json.loads(plan["protocol"])
    answers, completeness = rules.validate_answers(template, data.get("answers"))
    language = choice({"language": data.get("language", "en")}, "language", {"en", "hi", "mr"})
    if checkin["status"] == "completed":
        if encode(answers) != checkin["answers"] or language != checkin["language"]:
            raise Problem(409, "This check-in already has different answers")
        return submission_result(checkin, user, duplicate=True)
    now = now or datetime.now(timezone.utc)
    when = stamp(now)
    if checkin["status"] != "pending" or not checkin["due"] <= when < checkin["deadline"]:
        raise Problem(409, "This monitoring submission window is closed")
    history, metrics = {}, {}
    for q in template["questions"]:
        metric = q["id"]
        if q["type"] != "number" or metric not in answers:
            continue
        metrics[metric] = q["unit"]
        history[metric] = rows(db, """SELECT value,effective,source FROM observations
                                 WHERE hospital_id=? AND patient_id=? AND metric=? AND effective BETWEEN ? AND ?
                                 ORDER BY effective DESC,id LIMIT 50""",
                               (p["hospital_id"], p["id"], metric, stamp(now - timedelta(days=30)), when))
    assessment = rules.evaluate(protocol, answers, completeness, history, when)
    assessment.update({"patient_id": p["id"], "checkin_id": key, "questionnaire_version": template["version"]})
    for metric, unit in metrics.items():
        add_observation(db, user, p, {"metric": metric, "value": answers[metric], "unit": unit},
                        "simulation" if synthetic else "questionnaire", checkin=key, now=now)
    db.execute("""UPDATE checkins SET status='completed',submitted=?,author=?,answers=?,language=?,evaluation=?
               WHERE id=?""", (when, user["id"], encode(answers), language, encode(assessment), key))
    if assessment["priority"]:
        assessment["alert_id"] = raise_alert(db, checkin, plan, assessment["category"], assessment["priority"],
                                             assessment["explanation"], when)
        db.execute("UPDATE checkins SET evaluation=? WHERE id=?", (encode(assessment), key))
    audit(db, p["hospital_id"], user["id"], "checkin.submitted", key, p["id"], when)
    return submission_result(row(db, "SELECT * FROM checkins WHERE id=?", (key,)), user)


def submission_result(item, user, duplicate=False):
    result = {"id": item["id"], "status": item["status"], "submitted": item["submitted"], "duplicate": duplicate}
    if user["role"] in STAFF:
        result["evaluation"] = json.loads(item["evaluation"])
    return result


def observations(db, user, key, data):
    p = patient(db, user, key)
    parameters = [p["hospital_id"], key]
    query = "SELECT * FROM observations WHERE hospital_id=? AND patient_id=?"
    if "metric" in data:
        query += " AND metric=?"
        parameters.append(choice(data, "metric", rules.UNITS))
    return rows(db, query + " ORDER BY effective DESC,id LIMIT ? OFFSET ?", (*parameters, *page(data)))


def alert_list(db, user, data):
    allow(user, STAFF)
    predicate, parameters = patient_filters(user, data)
    if data.get("state") == "resolved":
        predicate += " AND a.state='resolved'"
    elif data.get("state") != "all":
        predicate += " AND a.state!='resolved'"
    return rows(db, f"""SELECT a.*,p.name AS patient_name FROM alerts a JOIN patients p ON p.id=a.patient_id
                       WHERE {predicate} ORDER BY a.priority DESC,a.created LIMIT ? OFFSET ?""",
                (*parameters, *page(data)))


def get_alert(db, user, key):
    allow(user, STAFF)
    alert = scoped_record(db, user, "alerts", key)
    checkin = scoped_record(db, user, "checkins", alert["checkin_id"])
    return {**alert, "events": rows(db, "SELECT * FROM alert_events WHERE alert_id=? ORDER BY created,id", (key,)),
            "evaluation": json.loads(checkin["evaluation"]) if checkin["evaluation"] else None}


TRANSITIONS = {
    "acknowledge": ({"new", "assigned", "escalated", "reopened"}, "acknowledged"),
    "review": ({"acknowledged"}, "under_review"),
    "record_action": ({"acknowledged", "under_review"}, "action_recorded"),
    "resolve": ({"action_recorded"}, "resolved"),
    "escalate": (set(OPEN_ALERTS) - {"escalated"}, "escalated"),
    "reopen": ({"resolved"}, "reopened"),
}


def transition(db, user, key, data):
    allow(user, WRITERS)
    alert = scoped_record(db, user, "alerts", key)
    action = choice(data, "action", set(TRANSITIONS) | {"override", "reassign"})
    reason = string(data, "reason", 2000)
    version = integer(data, "revision", 0, 1000000)
    if version != alert["revision"]:
        raise Problem(409, "Alert changed. Refresh the record before retrying.")
    now = stamp()
    if action in TRANSITIONS:
        allowed, state = TRANSITIONS[action]
        if alert["state"] not in allowed:
            raise Problem(409, "The alert cannot move to that state")
        if action in {"resolve", "reopen"}:
            allow(user, {"doctor"})
        if action == "resolve" and row(db, "SELECT 1 FROM tasks WHERE alert_id=? AND status='open'", (key,)):
            raise Problem(409, "Complete linked follow-up tasks before resolving this alert")
        if action == "reopen":
            alert.update(acknowledged=None, action_at=None, resolved=None)
        alert["state"] = state
        if action == "acknowledge" and not alert["acknowledged"]:
            alert["acknowledged"] = now
        if action == "record_action":
            alert["action_at"] = now
        if action == "resolve":
            alert["resolved"] = now
        if action == "escalate":
            notify(db, alert["hospital_id"], alert["assignee"], alert["patient_id"], "escalation", "A review alert was escalated.", now)
    elif action == "override":
        allow(user, {"doctor"})
        alert["priority"] = integer(data, "priority", 1, 3)
    else:
        allow(user, {"doctor"})
        alert["assignee"] = eligible_assignee(db, alert, string(data, "assignee", 64))
        notify(db, alert["hospital_id"], alert["assignee"], alert["patient_id"], "reassignment", "A review alert was assigned to you.", now)
    db.execute("""UPDATE alerts SET state=?,assignee=?,priority=?,acknowledged=?,action_at=?,resolved=?,revision=revision+1
               WHERE id=?""", (alert["state"], alert["assignee"], alert["priority"], alert["acknowledged"],
                               alert["action_at"], alert["resolved"], key))
    alert_event(db, key, alert["hospital_id"], alert["patient_id"], user["id"], action, reason, now)
    event(db, user, f"alert.{action}", key, alert["patient_id"])
    return get_alert(db, user, key)


def eligible_assignee(db, record, candidate):
    member = row(db, """SELECT u.id FROM access a JOIN users u ON u.id=a.user_id
                        WHERE a.hospital_id=? AND a.patient_id=? AND u.id=?
                        AND u.role IN ('doctor','nurse','coordinator')""",
                 (record["hospital_id"], record["patient_id"], candidate))
    if not member:
        raise Problem(422, "Choose an assigned care-team member")
    return member["id"]


def task_insert(db, hospital, patient_id, alert, title, assignee, when):
    key = uid()
    inserted = db.execute("""INSERT INTO tasks VALUES(?,?,?,?,?,?,'open',?,NULL,NULL)
                          ON CONFLICT(alert_id,title) DO NOTHING""", (key, hospital, patient_id, alert, title, assignee, when))
    return key if inserted.rowcount else None


def create_task(db, user, data):
    allow(user, WRITERS)
    key = string(data, "patient_id", 64)
    p = patient(db, user, key)
    alert = string(data, "alert_id", 64, required=False)
    if alert:
        linked = scoped_record(db, user, "alerts", alert)
        if linked["patient_id"] != key or linked["state"] == "resolved":
            raise Problem(422, "Choose an open alert for this patient")
    assignee = eligible_assignee(db, {**p, "patient_id": key}, string(data, "assignee", 64))
    title, now = string(data, "title", 180), stamp()
    task = task_insert(db, p["hospital_id"], key, alert, title, assignee, now)
    if not task:
        raise Problem(409, "A task with this title already exists for this alert")
    notify(db, p["hospital_id"], assignee, key, "task", "A follow-up task was assigned to you.", now)
    event(db, user, "task.created", task, key)
    return row(db, "SELECT * FROM tasks WHERE id=?", (task,))


def complete_task(db, user, key, data):
    allow(user, WRITERS)
    task = scoped_record(db, user, "tasks", key)
    if task["assignee"] != user["id"] and user["role"] != "doctor":
        raise Problem(403, "Only the assignee or an assigned doctor can close this task")
    if task["status"] != "open":
        raise Problem(409, "Task is already closed")
    status = choice(data, "status", {"completed", "unable_to_contact"})
    db.execute("UPDATE tasks SET status=?,completed=?,outcome=? WHERE id=?",
               (status, stamp(), string(data, "outcome", 2000), key))
    event(db, user, f"task.{status}", key, task["patient_id"])
    return row(db, "SELECT * FROM tasks WHERE id=?", (key,))


def list_owned(db, user, table, data, patient_id=None):
    if table == "tasks":
        allow(user, STAFF)
    predicate, args = scope(user)
    if patient_id:
        predicate += " AND p.id=?"
        args.append(patient_id)
    return rows(db, f"""SELECT e.*,p.name AS patient_name FROM {table} e JOIN patients p ON p.id=e.patient_id
                         WHERE {predicate} ORDER BY e.created DESC,e.id LIMIT ? OFFSET ?""", (*args, *page(data)))


def appointment(db, user, data, key=None):
    allow(user, WRITERS)
    now = stamp()
    if key:
        old = scoped_record(db, user, "appointments", key)
        status = choice(data, "status", {"scheduled", "completed", "cancelled", "missed"})
        if old["status"] != "scheduled":
            raise Problem(409, "Appointment has already been closed")
        scheduled = stamp(instant(data["scheduled"], "scheduled")) if "scheduled" in data else old["scheduled"]
        notes = string(data, "notes", 2000, required=False)
        if status in {"completed", "cancelled", "missed"} and not notes:
            raise Problem(422, "Record an appointment outcome")
        db.execute("UPDATE appointments SET scheduled=?,status=?,notes=? WHERE id=?", (scheduled, status, notes, key))
        p = patient(db, user, old["patient_id"])
    else:
        p = patient(db, user, string(data, "patient_id", 64))
        key, status = uid(), "scheduled"
        scheduled = stamp(instant(data.get("scheduled"), "scheduled"))
        db.execute("INSERT INTO appointments VALUES(?,?,?,?,?,'scheduled',NULL,?,?)",
                   (key, p["hospital_id"], p["id"], string(data, "title", 180), scheduled, user["id"], now))
    event(db, user, f"appointment.{status}", key, p["id"])
    for recipient in rows(db, """SELECT u.id FROM users u JOIN access a ON u.id=a.user_id
                                   WHERE a.patient_id=? AND u.role IN ('patient','caregiver')""", (p["id"],)):
        notify(db, p["hospital_id"], recipient["id"], p["id"], "appointment", f"An appointment was {status}.", now)
    return row(db, "SELECT * FROM appointments WHERE id=?", (key,))


def inbox(db, user, data):
    predicate, args = scope(user)
    return rows(db, f"""SELECT n.* FROM notifications n JOIN patients p ON p.id=n.patient_id
                       WHERE {predicate} AND n.user_id=? ORDER BY n.created DESC LIMIT ? OFFSET ?""",
                (*args, user["id"], *page(data)))


def read_notification(db, user, key):
    entry = scoped_record(db, user, "notifications", key)
    if entry["user_id"] != user["id"]:
        raise Problem(404, "Notification not found")
    db.execute("UPDATE notifications SET read_at=COALESCE(read_at,?) WHERE id=?", (stamp(), key))
    event(db, user, "notification.read", key, entry["patient_id"])
    return {"id": key}


def ingest(db, user, data):
    allow(user, READERS)
    key = string(data, "patient_id", 64)
    p = patient(db, user, key)
    measurements = data.get("measurements")
    if not isinstance(measurements, list) or not 1 <= len(measurements) <= 200 or any(not isinstance(m, dict) for m in measurements):
        raise Problem(422, "Supply 1–200 measurement objects")
    source = choice({"source": data.get("source", "manual")}, "source", {"manual", "simulation"})
    if source == "simulation":
        allow(user, {"admin", "doctor"})
        if not p["synthetic"]:
            raise Problem(422, "Simulation requires a synthetic patient")
    return {"items": [add_observation(db, user, p, item, source) for item in measurements]}
