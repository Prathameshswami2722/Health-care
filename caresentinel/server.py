"""Starlette entry point for CareSentinel AI."""

import asyncio
import json
import logging
import os
import re
import secrets
import sqlite3
from collections import OrderedDict
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from threading import Event
from time import monotonic
from urllib.parse import urlsplit

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocketDisconnect

from . import analytics, care, discharge, documents, fhir, protocols, research, simulation
from .store import Problem, Store, audit, authenticate, create_user, login, row, session_key, stamp, uid

log = logging.getLogger("caresentinel")
WEB = Path(__file__).with_name("web")
PREFIX = "/api/v1"
COOKIE = "caresentinel_session"
MAX_BODY = 3 * 1024 * 1024

API = []


def route(path, method, handler, summary, *, write=False, public=False, body=False, tags="Care"):
    API.append((path, method, handler, summary, write, public, body, tags))


def identity(db, user, p, data):
    return user


def user_logout(db, user, p, data):
    db.execute("DELETE FROM sessions WHERE token_hash=?", (session_key(data["_session"]),))
    audit(db, user["hospital_id"], user["id"], "session.logout", user["id"])
    response = JSONResponse({"signed_out": True})
    response.delete_cookie(COOKIE, httponly=True, samesite="strict")
    return response


def original(db, user, p, data):
    document = documents.permitted_document(db, user, p["id"])
    return Response(document["content"], media_type="application/octet-stream",
                    headers={"Content-Disposition": 'attachment; filename="clinical-document"'})


def observe(db, user, p, data):
    return care.ingest(db, user, {"patient_id": p["id"], "measurements": [data]})["items"][0]


route("/auth/login", "POST", None, "Create an authenticated session", write=True, public=True, body=True, tags="Auth")
route("/auth/demo", "GET", None, "Check public demo availability", public=True, tags="Auth")
route("/auth/demo", "POST", None, "Create a private synthetic demo workspace", write=True, public=True, tags="Auth")
route("/auth/me", "GET", identity, "Get current identity", tags="Auth")
route("/auth/logout", "POST", user_logout, "Revoke the current session", write=True, tags="Auth")
route("/users", "GET", lambda db,u,p,d: care.directory(db,u), "List eligible hospital users", tags="Admin")
route("/users", "POST", lambda db,u,p,d: care.add_user(db,u,d), "Create a hospital user", write=True, body=True, tags="Admin")
route("/patients", "GET", lambda db,u,p,d: care.patient_list(db,u,d), "Search scoped patient records")
route("/patients", "POST", lambda db,u,p,d: care.add_patient(db,u,d), "Register a patient", write=True, body=True)
route("/patients/{id}", "GET", lambda db,u,p,d: care.patient_detail(db,u,p["id"]), "Read patient profile")
route("/patients/{id}/access", "POST", lambda db,u,p,d: care.access_change(db,u,p["id"],d), "Grant or revoke scoped access", write=True, body=True)
route("/patients/{id}/diagnoses", "POST", lambda db,u,p,d: care.add_diagnosis(db,u,p["id"],d), "Record a diagnosis", write=True, body=True)
route("/patients/{id}/records", "POST", lambda db,u,p,d: care.add_record(db,u,p["id"],d), "Add a longitudinal record", write=True, body=True)
route("/patients/{id}/discharges", "POST", lambda db,u,p,d: discharge.record_review(db,u,p["id"],d), "Record discharge and follow-up checklist", write=True, body=True)
route("/patients/{id}/discharges", "GET", lambda db,u,p,d: discharge.list_reviews(db,u,p["id"]), "Read discharge checklists")
route("/patients/{id}/timeline", "GET", lambda db,u,p,d: care.timeline(db,u,p["id"],d), "Read the patient timeline")
route("/patients/{id}/observations", "GET", lambda db,u,p,d: care.observations(db,u,p["id"],d), "List patient observations")
route("/patients/{id}/observations", "POST", observe, "Record a measurement", write=True, body=True)
route("/patients/{id}/monitoring-plans", "GET", lambda db,u,p,d: care.list_plans(db,u,p["id"]), "List monitoring plans", tags="Monitoring")
route("/monitoring-plans", "POST", lambda db,u,p,d: care.create_plan(db,u,d), "Approve a monitoring plan", write=True, body=True, tags="Monitoring")
route("/monitoring-plans/{id}", "PATCH", lambda db,u,p,d: care.change_plan(db,u,p["id"],d), "Change plan status", write=True, body=True, tags="Monitoring")
route("/patients/{id}/check-ins", "GET", lambda db,u,p,d: care.checkin_list(db,u,p["id"],d), "List scheduled check-ins", tags="Monitoring")
route("/check-ins/{id}/submit", "POST", lambda db,u,p,d: care.submit_checkin(db,u,p["id"],d), "Submit a versioned check-in", write=True, body=True, tags="Monitoring")
route("/telemetry/ingest", "POST", lambda db,u,p,d: care.ingest(db,u,d), "Ingest a transactional telemetry batch", write=True, body=True, tags="Monitoring")
route("/alerts", "GET", lambda db,u,p,d: care.alert_list(db,u,d), "List the scoped clinical queue", tags="Monitoring")
route("/alerts/{id}", "GET", lambda db,u,p,d: care.get_alert(db,u,p["id"]), "Read alert evidence and events", tags="Monitoring")
route("/alerts/{id}/transition", "POST", lambda db,u,p,d: care.transition(db,u,p["id"],d), "Transition an alert with its current revision", write=True, body=True, tags="Monitoring")
route("/clinical-tasks", "GET", lambda db,u,p,d: care.list_owned(db,u,"tasks",d,d.get("patient_id")), "List care tasks")
route("/clinical-tasks", "POST", lambda db,u,p,d: care.create_task(db,u,d), "Assign a care task", write=True, body=True)
route("/clinical-tasks/{id}/complete", "POST", lambda db,u,p,d: care.complete_task(db,u,p["id"],d), "Record task outcome", write=True, body=True)
route("/appointments", "GET", lambda db,u,p,d: care.list_owned(db,u,"appointments",d,d.get("patient_id")), "List appointments")
route("/appointments", "POST", lambda db,u,p,d: care.appointment(db,u,d), "Schedule an appointment", write=True, body=True)
route("/appointments/{id}", "PATCH", lambda db,u,p,d: care.appointment(db,u,d,p["id"]), "Update an appointment", write=True, body=True)
route("/notifications", "GET", lambda db,u,p,d: care.inbox(db,u,d), "Read the session inbox")
route("/notifications/{id}/read", "POST", lambda db,u,p,d: care.read_notification(db,u,p["id"]), "Mark an in-app notification read", write=True)
route("/analytics/overview", "GET", lambda db,u,p,d: analytics.overview(db,u,d), "Get scoped operating metrics", tags="Analytics")
route("/analytics/readmissions", "GET", lambda db,u,p,d: analytics.readmissions(db,u,d), "Get recorded local 30-day returns", tags="Analytics")
route("/audit-logs", "GET", lambda db,u,p,d: analytics.audit_log(db,u,d), "Read the hospital audit chain", tags="Admin")
route("/models", "GET", lambda db,u,p,d: research.registry(db,u), "List research models and applicability", tags="Research")
route("/models/{id}/performance", "GET", lambda db,u,p,d: research.performance(db,u,p["id"]), "Read held-out research evaluation", tags="Research")
route("/model-monitoring", "GET", lambda db,u,p,d: research.monitoring(db,u), "Get observed research inference metrics", tags="Research")
route("/risk-assessments", "POST", "infer", "Score a synthetic diabetes discharge encounter", body=True, tags="Research")
route("/documents", "GET", lambda db,u,p,d: documents.list_documents(db,u,d), "List authorised clinical documents", tags="Documents")
route("/documents/upload", "POST", lambda db,u,p,d: documents.upload(db,u,d), "Upload a bounded PDF or UTF-8 text file", write=True, body=True, tags="Documents")
route("/documents/{id}", "GET", lambda db,u,p,d: documents.detail(db,u,p["id"]), "Read extraction and verification state", tags="Documents")
route("/documents/{id}/download", "GET", original, "Download original using session authorisation", tags="Documents")
route("/documents/{id}/extract", "POST", lambda db,u,p,d: documents.extract(db,u,p["id"]), "Extract local text with page references", write=True, tags="Documents")
route("/documents/{id}/verify", "POST", lambda db,u,p,d: documents.verify(db,u,p["id"],d), "Record clinician verification", write=True, body=True, tags="Documents")
route("/clinical-assistant/query", "POST", lambda db,u,p,d: documents.query(db,u,d), "Retrieve patient-scoped cited evidence", write=True, body=True, tags="Documents")
route("/fhir/patients/{id}/export", "GET", lambda db,u,p,d: fhir.export(db,u,p["id"]), "Export a patient collection Bundle", tags="FHIR")
route("/fhir/patients/{id}/observations", "POST", lambda db,u,p,d: fhir.import_observations(db,u,p["id"],d), "Import supported R4 observations", write=True, body=True, tags="FHIR")
route("/simulations", "GET", lambda db,u,p,d: simulation.status(db,u), "List synthetic runs and measured results", tags="Simulation")
route("/simulations", "POST", lambda db,u,p,d: simulation.create(db,u,d), "Queue a synthetic scenario run", write=True, body=True, tags="Simulation")
route("/simulations/{id}", "PATCH", lambda db,u,p,d: simulation.control(db,u,p["id"],d.get("status")), "Pause, resume, or cancel a simulation", write=True, body=True, tags="Simulation")
route("/conditions", "GET", lambda db,u,p,d: protocols.CONDITIONS, "Read supported monitoring conditions", tags="Monitoring")


def openapi():
    paths = {}
    placeholders = re.compile(r"\{(\w+)\}")
    for path, method, _, summary, _, public, body, group in API:
        item = {"summary": summary, "tags": [group],
                "responses": {"200": {"description": "Success"}, "401": {"description": "Authentication required"},
                              "422": {"description": "Invalid input"}},
                "operationId": method.lower() + "_" + path.strip("/").replace("/", "_").replace("-", "_").replace("{", "").replace("}", "")}
        if not public:
            item["security"] = [{"session": []}]
        if names := placeholders.findall(path):
            item["parameters"] = [{"in": "path", "name": name, "required": True, "schema": {"type": "string"}} for name in names]
        if body:
            item["requestBody"] = {"required": True, "content": {"application/json": {"schema": {"type": "object"}}}}
        paths.setdefault(PREFIX + path, {})[method.lower()] = item
    return {"openapi": "3.1.0", "info": {"title": "CareSentinel AI API", "version": "0.1.0"},
            "paths": paths, "components": {"securitySchemes": {"session": {"type": "apiKey", "in": "cookie", "name": COOKIE}}}}


def check_origin(conn):
    origin = conn.headers.get("origin")
    if not origin:
        return conn.headers.get("sec-fetch-site") not in {"cross-site", "same-site"}
    source = urlsplit(origin)
    return source.scheme in {"http", "https"} and source.netloc.lower() == conn.headers.get("host", "").lower()


async def json_body(request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise Problem(415, "Send application/json")
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > MAX_BODY:
            raise Problem(413, "Request is too large")
    try:
        data = json.loads(content)
    except (ValueError, UnicodeError, RecursionError):
        raise Problem(400, "Invalid JSON body") from None
    if not isinstance(data, dict):
        raise Problem(422, "The request body must be an object")
    return data


def create_demo_session(db):
    hospital = uid()
    db.execute("INSERT INTO hospitals VALUES(?,?,1)", (hospital, "CareSentinel Demo Workspace"))
    password = secrets.token_urlsafe(32)
    username = f"guest.{hospital}.admin"
    for role in ("admin", "doctor", "coordinator", "patient"):
        create_user(db, hospital, f"guest.{hospital}.{role}", password, role)
    user, token = login(db, username, password)
    # Each reviewer starts with a small, reproducible synthetic scenario.
    simulation.create(db, authenticate(db, token), {"population": 12, "rounds": 1, "seed": 42})
    return user, token


def endpoint(entry):
    path, method, handler, _, write, public, body, _ = entry

    async def handle(request):
        state = request.app.state
        token = request.cookies.get(COOKIE)
        request_id = uid()
        try:
            if method != "GET" and not check_origin(request):
                raise Problem(403, "Cross-origin writes are blocked")
            if path in {"/auth/login", "/risk-assessments", "/documents/upload", "/telemetry/ingest"} or (path == "/auth/demo" and method == "POST"):
                identity_key = request.client.host if request.client else "local"
                if path == "/risk-assessments" and token:
                    identity_key = session_key(token)
                quotas = {"/auth/login": 12, "/auth/demo": 4, "/telemetry/ingest": 240}
                quota = quotas.get(path, 30)
                rate_key = (path, identity_key)
                elapsed = monotonic()
                while state.rate and next(iter(state.rate.values()))[0] <= elapsed - 60:
                    state.rate.popitem(last=False)
                first, count = state.rate.get(rate_key, (elapsed, 0))
                if count >= quota or (len(state.rate) >= 10000 and rate_key not in state.rate):
                    raise Problem(429, "Request rate exceeded")
                state.rate[rate_key] = (first, count + 1)
            payload = await json_body(request) if body else dict(request.query_params)

            def call():
                if handler == "infer":
                    with state.store.transaction() as db:
                        owner = authenticate(db, token)
                    return research.infer(state.store, owner, payload)
                with state.store.transaction(write=write) as db:
                    if public:
                        from .store import string

                        if path == "/auth/demo":
                            if method == "GET":
                                return {"enabled": state.public_demo}
                            if not state.public_demo:
                                raise Problem(403, "Public demo access is disabled")
                            user, secret = create_demo_session(db)
                        else:
                            user, secret = login(db, string(payload, "username", 120), string(payload, "password", 250))
                        response = JSONResponse(user)
                        response.set_cookie(COOKIE, secret, max_age=28800, samesite="strict", httponly=True,
                                            secure=state.secure, path="/")
                        return response
                    user = authenticate(db, token)
                    if path == "/auth/logout":
                        payload["_session"] = token
                    return handler(db, user, request.path_params, payload)

            result = await run_in_threadpool(call)
            response = result if isinstance(result, Response) else JSONResponse(result)
        except Problem as exc:
            response = JSONResponse({"error": exc.message, "request_id": request_id}, status_code=exc.status)
        except sqlite3.Error:
            log.exception("Database request failed path_template=%s request_id=%s", path, request_id)
            response = JSONResponse({"error": "Database operation failed", "request_id": request_id}, status_code=503)
        except Exception:
            log.exception("Request failed path_template=%s request_id=%s", path, request_id)
            response = JSONResponse({"error": "The request could not be completed", "request_id": request_id}, status_code=500)
        response.headers["X-Request-ID"] = request_id
        return response

    return handle


async def live(socket):
    if not check_origin(socket):
        await socket.close(code=1008)
        return
    token = socket.cookies.get(COOKIE)
    store = socket.app.state.store

    def revision():
        with store.transaction() as db:
            return analytics.changes(db, authenticate(db, token))

    try:
        current = await run_in_threadpool(revision)
    except Problem:
        await socket.close(code=1008)
        return
    await socket.accept()
    try:
        await socket.send_json({"type": "ready", "revision": current})
        while True:
            try:
                received = await asyncio.wait_for(socket.receive(), timeout=1.25)
                if received["type"] == "websocket.disconnect":
                    return
                await socket.close(code=1008)
                return
            except TimeoutError:
                pass
            newer = await run_in_threadpool(revision)
            if newer != current:
                await socket.send_json({"type": "refresh", "revision": newer})
                current = newer
    except WebSocketDisconnect:
        pass
    except Problem:
        await socket.close(code=1008)
    except sqlite3.Error:
        await socket.close(code=1011)


async def health(request):
    return JSONResponse({"status": "ok"})


async def readiness(request):
    try:
        with request.app.state.store.transaction() as db:
            row(db, "SELECT version FROM migrations ORDER BY version DESC LIMIT 1")
    except sqlite3.Error:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return JSONResponse({"status": "ready", "research_report": research.evaluation() is not None})


def maintenance(store):
    with store.transaction(write=True) as db:
        care.process_schedules(db)
        return row(db, "SELECT id FROM simulation_runs WHERE status='queued' ORDER BY started LIMIT 1")


def run_job(store, key, stop):
    try:
        simulation.run_simulation(store, key, stop)
    except Exception:
        log.exception("Simulation failed")
        with store.transaction(write=True) as db:
            db.execute("""UPDATE simulation_runs SET status='failed',finished=?,stats=?
                          WHERE id=? AND status IN ('queued','running','paused')""",
                       (stamp(), '{"error":"Simulation execution failed"}', key))


class SecurityHeaders:
    headers = (
        (b"cache-control", b"no-store"),
        (b"x-content-type-options", b"nosniff"),
        (b"referrer-policy", b"no-referrer"),
        (b"x-frame-options", b"DENY"),
        (b"content-security-policy",
         b"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
         b"base-uri 'none'; form-action 'self'; frame-ancestors 'none'; object-src 'none'"),
    )

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def secured_send(message):
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), *self.headers]}
            await send(message)

        await self.app(scope, receive, secured_send if scope["type"] == "http" else send)


def prepare_store(store):
    store.migrate()
    if demo_password := os.getenv("CARESENTINEL_DEMO_PASSWORD"):
        from .cli import seed_demo

        try:
            seed_demo(store, demo_password)
        except Problem as exc:
            log.error("Failed to seed demo users: %s", exc.message)


def create_app(path=None):
    @asynccontextmanager
    async def lifespan(app):
        await run_in_threadpool(prepare_store, app.state.store)
        stop = Event()

        async def tick():
            job = None
            while not stop.is_set():
                try:
                    queued = await run_in_threadpool(maintenance, app.state.store)
                    if queued and (job is None or job.done()):
                        job = asyncio.create_task(run_in_threadpool(run_job, app.state.store, queued["id"], stop))
                except sqlite3.Error:
                    log.exception("Schedule worker error")
                await asyncio.sleep(.75)
            if job:
                await job

        # Single-instance local worker; a restarted process can identify incomplete runs.
        with app.state.store.transaction(write=True) as db:
            db.execute("""UPDATE simulation_runs SET status='interrupted',finished=?
                          WHERE status IN ('running','paused')""", (stamp(),))
        scheduler = None if os.getenv("VERCEL") else asyncio.create_task(tick())
        try:
            yield
        finally:
            stop.set()
            if scheduler:
                await scheduler

    all_routes = [Route(PREFIX + path, endpoint(entry), methods=[method]) for entry in API for path, method in [entry[:2]]]

    def file(name):
        async def get(request):
            return FileResponse(WEB / name)
        return get

    async def schema(request):
        return JSONResponse(openapi())

    app = Starlette(routes=[*all_routes, WebSocketRoute(PREFIX + "/live", live),
                            Route("/health", health), Route("/ready", readiness), Route("/openapi.json", schema),
                            Route("/docs", file("docs.html")), Route("/", file("index.html")),
                            Route("/app.js", file("app.js")), Route("/style.css", file("style.css")),
                            Route("/docs.js", file("docs.js"))], lifespan=lifespan)
    default_db = "/tmp/caresentinel/platform.db" if os.getenv("VERCEL") else ".caresentinel/platform.db"
    app.state.store = Store(path or os.getenv("CARESENTINEL_DB", default_db))
    default_secure = "1" if os.getenv("VERCEL") else "0"
    app.state.secure = os.getenv("CARESENTINEL_SECURE_COOKIE", default_secure) == "1"
    app.state.rate = OrderedDict()
    app.state.public_demo = os.getenv("CARESENTINEL_PUBLIC_DEMO") == "1"

    app.add_middleware(SecurityHeaders)
    return app


app = create_app()
