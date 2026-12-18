"""Scenario runner driven by a reproducible seed and the real care services."""

import json
import random
import statistics
import time
from datetime import datetime, timedelta, timezone

from . import care, protocols
from .store import Problem, allow, encode, instant, integer, row, rows, stamp, uid

SCENARIOS = ("stable", "worsening", "sudden", "missed", "inconsistent", "disconnected", "duplicate",
             "out_of_order", "multiple_conditions", "recovery")


def create(db, user, data):
    allow(user, {"admin"})
    if not user["synthetic"]:
        raise Problem(403, "Simulations require a synthetic hospital")
    if row(db, "SELECT 1 FROM simulation_runs WHERE hospital_id=? AND status IN ('queued','running','paused')",
           (user["hospital_id"],)):
        raise Problem(409, "A simulation is already active")
    size = integer(data, "population", 1, 1000, 500)
    seed = integer(data, "seed", 0, 2**31 - 1, 42)
    rounds = integer(data, "rounds", 1, 14, 3)
    key, now = uid(), stamp()
    db.execute("INSERT INTO simulation_runs VALUES(?,?,?,?,?,?,?,NULL,'queued',NULL)",
               (key, user["hospital_id"], user["id"], size, seed, rounds, now))
    care.event(db, user, "simulation.queued", key)
    return {"id": key, "population": size, "rounds": rounds, "status": "queued"}


def status(db, user):
    allow(user, {"admin"})
    return [care.unpack(item, "stats") for item in rows(db, "SELECT * FROM simulation_runs WHERE hospital_id=? ORDER BY started DESC LIMIT 30",
                                                      (user["hospital_id"],))]


def control(db, user, key, action):
    allow(user, {"admin"})
    item = row(db, "SELECT * FROM simulation_runs WHERE hospital_id=? AND id=?", (user["hospital_id"], key))
    allowed = {"paused": {"queued", "running"}, "running": {"paused"}, "cancelled": {"queued", "running", "paused"}}
    if not item or action not in allowed or item["status"] not in allowed[action]:
        raise Problem(409, "The run cannot move to that state")
    db.execute("UPDATE simulation_runs SET status=?,finished=? WHERE id=?",
               (action, stamp() if action == "cancelled" else None, key))
    care.event(db, user, f"simulation.{action}", key)
    return {"id": key, "status": action}


def wait_if_paused(store, key, stop):
    while not stop.is_set():
        with store.transaction() as db:
            state = row(db, "SELECT status FROM simulation_runs WHERE id=?", (key,))["status"]
        if state != "paused":
            return state in {"running", "queued"}
        stop.wait(.2)
    return False


def synthetic_answers(condition, scenario, index, rounds, rng):
    high = ((scenario == "worsening" and index >= 1) or
            (scenario == "sudden" and index == rounds - 1) or
            (scenario == "recovery" and index == 0))
    answers = {"medications_taken": scenario != "inconsistent", "concern": high}
    if condition == "heart_failure":
        answers.update(breathlessness=high, swelling=high, weight=round(74 + rng.random() + (index if high else 0), 2))
    elif condition == "oncology":
        answers.update(fever=high, pain_changed=high, temperature=round(36.4 + rng.random() + (1 if high else 0), 2))
    else:
        answers.update(glucose_measured=scenario != "inconsistent")
        if answers["glucose_measured"]:
            answers.update(glucose=round(110 + rng.random() * 15 + (index * 12 if high else 0), 2), glucose_context="fasting")
    if scenario == "disconnected":
        answers = {"concern": False}
    if high:
        answers["detail"] = "Synthetic worsening scenario requesting review."
    return answers


def provision(db, run, doctor, coordinator, portal, at):
    members = []
    for index in range(run["population"]):
        scenario = SCENARIOS[index % len(SCENARIOS)]
        condition = list(protocols.CONDITIONS)[index % len(protocols.CONDITIONS)]
        p = care.add_patient(db, doctor, {"name": f"Simulated patient {index + 1:04d} · {run['id'][:6]}",
                                          "department": protocols.CONDITIONS[condition]})
        db.execute("INSERT INTO simulation_patients VALUES(?,?)", (run["id"], p["id"]))
        if coordinator:
            care.access_change(db, doctor, p["id"], {"user_id": coordinator["id"], "operation": "grant"})
        if portal and index in {0, 1, 3}:
            care.access_change(db, doctor, p["id"], {"user_id": portal["id"], "operation": "grant"})
        conditions = [condition]
        if scenario == "multiple_conditions":
            conditions += [c for c in protocols.CONDITIONS if c != condition][:1]
        for value in conditions:
            d = care.add_diagnosis(db, doctor, p["id"], {"condition": value, "label": protocols.CONDITIONS[value]})
            plan = care.create_plan(db, doctor, {"patient_id": p["id"], "diagnosis_id": d["id"], "start": stamp(at),
                                                "interval_hours": 24, "grace_hours": 4, "mode": "synthetic"}, now=at)
            members.append((p, plan["id"], value, scenario))
    return members


def run_simulation(store, key, stop):
    started = time.perf_counter()
    with store.transaction(write=True) as db:
        run = row(db, "SELECT * FROM simulation_runs WHERE id=?", (key,))
        if not run or run["status"] not in {"queued", "running"}:
            return
        db.execute("UPDATE simulation_runs SET status='running' WHERE id=?", (key,))
        hospital = run["hospital_id"]
        doctor = row(db, "SELECT *,1 AS synthetic FROM users WHERE hospital_id=? AND role='doctor' ORDER BY username LIMIT 1", (hospital,))
        coordinator = row(db, "SELECT id FROM users WHERE hospital_id=? AND role='coordinator' ORDER BY username LIMIT 1", (hospital,))
        portal = row(db, "SELECT id FROM users WHERE hospital_id=? AND role='patient' ORDER BY username LIMIT 1", (hospital,))
        if not doctor:
            db.execute("UPDATE simulation_runs SET status='failed',finished=?,stats=? WHERE id=?",
                       (stamp(), encode({"error": "Create a doctor before starting the simulator."}), key))
            return
        base = datetime.now(timezone.utc) - timedelta(days=run["rounds"] - 1, hours=6)
        members = provision(db, run, doctor, coordinator, portal, base)

    rng, accepted, retried, skipped, latencies = random.Random(run["seed"]), 0, 0, 0, []
    for index in range(run["rounds"]):
        at = base + timedelta(days=index)
        for offset in range(0, len(members), 25):
            if not wait_if_paused(store, key, stop):
                return
            with store.transaction(write=True) as db:
                for p, plan_id, condition, scenario in members[offset:offset + 25]:
                    event_started = time.perf_counter()
                    plan = row(db, "SELECT * FROM plans WHERE id=?", (plan_id,))
                    care.schedule_plan(db, plan, at)
                    item = row(db, "SELECT id FROM checkins WHERE plan_id=? AND due=?", (plan_id, stamp(at)))
                    if scenario == "missed":
                        skipped += 1
                        continue
                    answers = synthetic_answers(condition, scenario, index, run["rounds"], rng)
                    care.submit_checkin(db, doctor, item["id"], {"answers": answers}, now=at, synthetic=True)
                    if scenario == "duplicate":
                        report = care.submit_checkin(db, doctor, item["id"], {"answers": answers}, now=at, synthetic=True)
                        retried += int(report["duplicate"])
                    if scenario == "out_of_order":
                        for minutes in (10, 20):
                            care.add_observation(db, doctor, p,
                                                 {"metric": "heart_rate", "value": 78, "unit": "/min",
                                                  "effective": stamp(at - timedelta(minutes=minutes))},
                                                 "simulation", now=at)
                    latencies.append((time.perf_counter() - event_started) * 1000)
                    accepted += 1
        with store.transaction(write=True) as db:
            care.process_schedules(db, at + timedelta(hours=5), hospital, run_id=key)
    with store.transaction(write=True) as db:
        state = row(db, "SELECT status FROM simulation_runs WHERE id=?", (key,))["status"]
        if state != "running":
            return
        if portal:
            demo_patient = members[0][0]
            diagnosis = row(db, "SELECT id FROM diagnoses WHERE patient_id=? ORDER BY created LIMIT 1", (demo_patient["id"],))
            care.create_plan(db, doctor, {"patient_id": demo_patient["id"], "diagnosis_id": diagnosis["id"],
                                          "interval_hours": 168, "grace_hours": 24, "mode": "patient_request"})
        counts = row(db, """SELECT count(*) AS alerts,count(DISTINCT a.checkin_id) AS flagged_checkins
                             FROM alerts a JOIN simulation_patients m ON m.patient_id=a.patient_id
                             WHERE m.run_id=? AND a.category!='missed_submission'""", (key,))
        elapsed = time.perf_counter() - started
        stats = {**counts, "populated": run["population"], "completed": accepted, "simulated_missing": skipped,
                 "deduplicated_retries": retried, "elapsed_seconds": elapsed,
                 "completed_per_second": accepted / elapsed, "p50_service_ms": statistics.median(latencies) if latencies else None,
                 "p95_service_ms": sorted(latencies)[int((len(latencies) - 1) * .95)] if latencies else None,
                 "manual_review_assumption": "Manually inspect every completed check-in once. Prioritised comparison counts check-ins that emitted alerts, plus separate missed-submission work."}
        db.execute("UPDATE simulation_runs SET status='completed',finished=?,stats=? WHERE id=? AND status='running'",
                   (stamp(), encode(stats), key))
