"""Run an authenticated synthetic-only HTTP exercise against a fresh local demo."""

import argparse
import asyncio
import concurrent.futures
import http.cookiejar
import json
import os
import statistics
import time
import urllib.parse
import urllib.request
from pathlib import Path

from websockets.asyncio.client import connect

ROOT = Path(__file__).resolve().parents[1]


class API:
    def __init__(self, base):
        self.base = base
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))

    def request(self, path, body=None, method=None):
        return self.call(self.opener, path, body, method)

    def call(self, opener, path, body=None, method=None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base + "/api/v1" + path, data=data, method=method,
                                         headers={"Content-Type": "application/json"} if data is not None else {})
        with opener.open(request, timeout=30) as response:
            return json.load(response)

    def login(self, role, password):
        self.request("/auth/login", {"username": "demo." + role, "password": password})

    def header(self):
        return "; ".join(f"{cookie.name}={cookie.value}" for cookie in self.cookies)


def timing(values):
    ordered = sorted(values)
    return {"p50": statistics.median(ordered), "p95": ordered[int(.95 * (len(ordered) - 1))],
            "p99": ordered[int(.99 * (len(ordered) - 1))]}


def wait_for_run(admin, key):
    for _ in range(180):
        run = next(item for item in admin.request("/simulations") if item["id"] == key)
        if run["status"] == "completed":
            return run
        if run["status"] in {"failed", "cancelled", "interrupted"}:
            raise RuntimeError(run["status"])
        time.sleep(.25)
    raise TimeoutError("Simulation did not finish")


async def complete_workflow(admin, doctor, coordinator, portal):
    queue = doctor.request("/alerts?limit=100")
    alert = next(item for item in queue if item["category"] != "missed_submission" and item["state"] == "assigned")
    patient = doctor.request("/patients/" + alert["patient_id"])
    record = doctor.request("/patients/" + patient["id"] + "/timeline")
    assert record
    checks = doctor.request("/patients/" + patient["id"] + "/check-ins")
    assert any(item["evaluation"] for item in checks)
    path = "/alerts/" + alert["id"] + "/transition"
    parsed = urllib.parse.urlsplit(doctor.base)
    websocket_url = urllib.parse.urlunsplit(("wss" if parsed.scheme == "https" else "ws", parsed.netloc, "/api/v1/live", "", ""))
    async with connect(websocket_url, additional_headers={"Cookie": doctor.header()}) as socket:
        ready = json.loads(await socket.recv())
        assert ready["type"] == "ready"
        start = time.perf_counter()
        acknowledged = doctor.request(path, {"action": "acknowledge", "revision": alert["revision"],
                                               "reason": "Reviewed synthetic symptoms and observation history."})
        change = json.loads(await asyncio.wait_for(socket.recv(), 6))
        assert change["type"] == "refresh" and change["revision"] > ready["revision"]
        sync = (time.perf_counter() - start) * 1000
    assignee = next(person["id"] for person in patient["care_team"] if person["role"] == "coordinator")
    task = doctor.request("/clinical-tasks", {"patient_id": patient["id"], "alert_id": alert["id"],
                                               "assignee": assignee, "title": "Synthetic follow-up contact"})
    action = doctor.request(path, {"action": "record_action", "revision": acknowledged["revision"],
                                   "reason": "Assigned contact to the care coordinator."})
    coordinator.request("/clinical-tasks/" + task["id"] + "/complete",
                        {"status": "completed", "outcome": "Recorded the outcome of the synthetic contact."})
    doctor.request("/patients/" + patient["id"] + "/records", {"kind": "outcome", "title": "Synthetic follow-up outcome",
                                                                "detail": "Synthetic care coordination outcome recorded."})
    resolved = doctor.request(path, {"action": "resolve", "revision": action["revision"],
                                   "reason": "Synthetic follow-up outcome is documented."})
    assert resolved["state"] == "resolved"
    intake = portal.request("/patients")["items"]
    for p in intake:
        pending = [x for x in portal.request("/patients/" + p["id"] + "/check-ins") if x["status"] == "pending"]
        if pending:
            submitted = portal.request("/check-ins/" + pending[0]["id"] + "/submit", {"answers": {"concern": False}})
            assert submitted["status"] == "completed"
            break
    else:
        raise RuntimeError("Expected one interactive patient check-in")
    return {"realtime_update_ms": sync, "portal_submission_completed": True, "alert_resolved": True,
            "patient_outcome_recorded": True, "audit_rows_sampled": len(admin.request("/audit-logs?limit=100"))}


def mixed_load(api, patient_ids, run_id):
    cookie = api.header()

    def request(index):
        started = time.perf_counter()
        telemetry = index % 3 == 0
        opener = urllib.request.build_opener()
        opener.addheaders = [("Cookie", cookie)]
        try:
            if telemetry:
                patient = patient_ids[index % len(patient_ids)]
                body = {"patient_id": patient, "source": "simulation", "measurements": [
                    {"metric": "heart_rate", "value": 77, "unit": "/min", "event_key": f"bench-{run_id}-{index}-{j}"}
                    for j in range(10)]}
                result = api.call(opener, "/telemetry/ingest", body)
                assert len(result["items"]) == 10
            else:
                api.call(opener, "/analytics/overview" if index % 3 == 1 else "/alerts?limit=25")
            passed = True
        except Exception:
            passed = False
        return telemetry, passed, (time.perf_counter() - started) * 1000

    started = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(request, range(180)))
    elapsed = time.perf_counter() - started
    accepted = sum(10 for telemetry, passed, _ in results if telemetry and passed)
    return {"requests": len(results), "errors": sum(not passed for _, passed, _ in results), "concurrent_clients": 12,
            "wall_seconds": elapsed, "telemetry_events": accepted,
            "mixed_telemetry_events_per_second": accepted / elapsed,
            "overall_http_ms": timing([millis for _, _, millis in results]),
            "telemetry_http_ms": timing([millis for telemetry, _, millis in results if telemetry])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, default=Path("reports/platform_benchmark.json"))
    opts = parser.parse_args()
    password = os.environ["CARESENTINEL_DEMO_PASSWORD"]
    admin, doctor, coordinator, portal = [API(opts.base) for _ in range(4)]
    for client, role in zip((admin, doctor, coordinator, portal), ("admin", "doctor", "coordinator", "patient")):
        client.login(role, password)
    assert admin.request("/auth/me")["synthetic"]
    run = admin.request("/simulations", {"population": 500, "seed": 42, "rounds": 3})
    run = wait_for_run(admin, run["id"])
    flow = asyncio.run(complete_workflow(admin, doctor, coordinator, portal))
    evaluation = json.loads((ROOT / "reports/research_evaluation.json").read_text())
    research_request = {"model": "uci-diabetes-readmission", "horizon_days": 30, "prediction_point": "discharge",
                        "cohort": "hospitalized_diabetes_cohort", "synthetic": True, "features": evaluation["reference"]}
    research = [doctor.request("/risk-assessments", research_request)["elapsed_ms"] for _ in range(10)]
    patients = admin.request("/patients?limit=100")["items"]
    load = mixed_load(admin, [x["id"] for x in patients], run["id"])
    payload = {"simulation": run["stats"], "workflow": flow, "research_inference_ms": timing(research), "http_load": load}
    opts.output.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))
    if load["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
