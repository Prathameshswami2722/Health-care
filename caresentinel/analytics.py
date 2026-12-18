"""Scoped operational statistics and measured cohort outcomes."""

from .care import page, patient_filters
from .store import STAFF, Problem, allow, instant, row, rows, stamp


def overview(db, user, data):
    allow(user, STAFF)
    predicate, args = patient_filters(user, data)
    after = stamp(instant(data["from"], "from")) if "from" in data else "0000"
    before = stamp(instant(data["to"], "to")) if "to" in data else "9999"
    if after >= before:
        raise Problem(422, "The end of the period must be after the start")
    cohort = f"WITH cohort AS (SELECT p.* FROM patients p WHERE {predicate})"

    def query(statement, *values):
        return rows(db, cohort + " " + statement, (*args, *values))

    summary = query("""
        SELECT count(*) AS registered,
        count(*) FILTER(WHERE EXISTS(SELECT 1 FROM plans m WHERE m.patient_id=p.id AND m.status='active')) AS monitored,
        count(*) FILTER(WHERE (SELECT kind FROM records r WHERE r.patient_id=p.id
            AND r.kind IN ('admission','discharge') ORDER BY effective DESC,created DESC LIMIT 1)='admission') AS admitted,
        count(*) FILTER(WHERE EXISTS(SELECT 1 FROM records r WHERE r.patient_id=p.id
            AND r.kind='discharge' AND effective>=? AND effective<?)) AS discharged
        FROM cohort p
    """, after, before)[0]
    submission = query("""
        SELECT count(*) FILTER(WHERE c.status='completed') AS completed,
               count(*) FILTER(WHERE c.status='missed') AS missed,
               count(*) FILTER(WHERE c.status='pending') AS pending
        FROM checkins c JOIN cohort p ON p.id=c.patient_id WHERE c.due>=? AND c.due<?
    """, after, before)[0]
    alerts = query("""
        SELECT count(DISTINCT a.patient_id) FILTER(WHERE a.state!='resolved') AS awaiting_review,
        count(*) FILTER(WHERE a.state!='resolved' AND a.priority>=2) AS priority_alerts,
        count(*) FILTER(WHERE a.state!='resolved') AS unresolved_alerts,
        count(*) AS total_alerts,
        avg((julianday(a.acknowledged)-julianday(a.created))*1440) AS mean_ack_minutes,
        avg((julianday(a.action_at)-julianday(a.created))*1440) AS mean_action_minutes
        FROM alerts a JOIN cohort p ON p.id=a.patient_id WHERE a.created>=? AND a.created<?
    """, after, before)[0]
    tasks = query("""
        SELECT count(*) AS tasks_total, count(*) FILTER(WHERE t.status='completed') AS tasks_completed,
        count(*) FILTER(WHERE t.status='unable_to_contact') AS tasks_unable_to_contact
        FROM tasks t JOIN cohort p ON p.id=t.patient_id WHERE t.created>=? AND t.created<?
    """, after, before)[0]
    return {**summary, **submission, **alerts, **tasks, "synthetic": bool(user["synthetic"]),
            "department_distribution": query("SELECT department,count(*) AS count FROM cohort GROUP BY department ORDER BY count DESC,department"),
            "monitoring_trend": query("""
                SELECT substr(c.due,1,10) AS day,count(*) FILTER(WHERE c.status='completed') AS completed,
                       count(*) FILTER(WHERE c.status='missed') AS missed,count(*) AS scheduled
                FROM checkins c JOIN cohort p ON p.id=c.patient_id WHERE c.due>=? AND c.due<?
                GROUP BY day ORDER BY day DESC LIMIT 90
            """, after, before)[::-1]}


def readmissions(db, user, data):
    allow(user, STAFF)
    predicate, args = patient_filters(user, data)
    after = stamp(instant(data["from"], "from")) if "from" in data else "0000"
    before = stamp(instant(data["to"], "to")) if "to" in data else stamp()
    if after >= before:
        raise Problem(422, "The end of the period must be after the start")
    result = rows(db, f"""
        SELECT p.department, count(*) AS eligible_discharges,
        sum(EXISTS(SELECT 1 FROM records a WHERE a.patient_id=p.id AND a.kind='admission'
             AND a.effective>d.effective AND julianday(a.effective)<julianday(d.effective)+30)) AS observed_returns
        FROM patients p JOIN records d ON d.patient_id=p.id AND d.kind='discharge'
        WHERE {predicate} AND d.effective>=? AND julianday(d.effective)+30<=julianday(?)
        GROUP BY p.department ORDER BY p.department
    """, (*args, after, before))
    return {"departments": [{**r, "rate": r["observed_returns"] / r["eligible_discharges"]} for r in result],
            "definition": "Recorded admissions within 30 days of a recorded discharge with a complete elapsed time window. Capture is limited to entries in this system.",
            "synthetic": bool(user["synthetic"])}


def audit_log(db, user, data):
    allow(user, {"admin"})
    return rows(db, "SELECT * FROM audit WHERE hospital_id=? ORDER BY seq DESC LIMIT ? OFFSET ?",
                (user["hospital_id"], *page(data)))


def changes(db, user):
    predicate, args = patient_filters(user, {})
    latest = row(db, f"""SELECT COALESCE(max(e.seq),0) AS revision
                 FROM audit e JOIN patients p ON p.id=e.patient_id WHERE {predicate}""", args)
    own = row(db, """SELECT COALESCE(max(seq),0) AS revision FROM audit WHERE hospital_id=?
                     AND action IN ('access.grant','access.revoke') AND target=?""",
              (user["hospital_id"], user["id"]))
    return max(latest["revision"], own["revision"])
