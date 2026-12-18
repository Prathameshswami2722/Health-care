"""Private document storage, local text extraction, and source-grounded retrieval."""

import base64
import binascii
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .care import READERS, WRITERS, event, page
from .store import STAFF, Problem, allow, choice, encode, patient, row, rows, scope, scoped_record, stamp, string, uid

MAX_UPLOAD = 2 * 1024 * 1024
SUMMARY = "id,hospital_id,patient_id,name,media_type,sha256,status,author,created,verified_by,verified_at,verification_note"


def upload(db, user, data):
    allow(user, READERS)
    p = patient(db, user, string(data, "patient_id", 64))
    filename = string(data, "name", 150)
    if any(c in filename for c in ("/", "\\", "\r", "\n")):
        raise Problem(422, "Use a plain document filename")
    kind = choice(data, "media_type", {"application/pdf", "text/plain"})
    payload = data.get("content")
    if not isinstance(payload, str) or len(payload) > ((MAX_UPLOAD + 2) // 3) * 4:
        raise Problem(413, "Document must be 2 MiB or smaller")
    try:
        content = base64.b64decode(payload, validate=True)
        if kind == "text/plain":
            content.decode("utf-8")
    except (UnicodeError, binascii.Error, ValueError):
        raise Problem(422, "Invalid document encoding") from None
    if not content or len(content) > MAX_UPLOAD:
        raise Problem(422, "Invalid document size")
    if kind == "application/pdf" and not content.startswith(b"%PDF-"):
        raise Problem(422, "Expected a PDF document")
    if kind == "text/plain" and b"\x00" in content:
        raise Problem(422, "Expected a UTF-8 text document")
    digest = hashlib.sha256(content).hexdigest()
    item = row(db, f"SELECT {SUMMARY} FROM documents WHERE hospital_id=? AND patient_id=? AND sha256=?",
               (p["hospital_id"], p["id"], digest))
    if item:
        return {**item, "duplicate": True}
    key, now = uid(), stamp()
    db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?,?,'uploaded',NULL,?,?,NULL,NULL,NULL)",
               (key, p["hospital_id"], p["id"], filename, kind, digest, content, user["id"], now))
    event(db, user, "document.uploaded", key, p["id"])
    return row(db, f"SELECT {SUMMARY} FROM documents WHERE id=?", (key,))


def list_documents(db, user, data):
    predicate, args = scope(user)
    if key := string(data, "patient_id", 64, required=False):
        predicate += " AND p.id=?"
        args.append(key)
    if user["role"] not in STAFF:
        predicate += " AND (d.author=? OR d.status='verified')"
        args.append(user["id"])
    columns = ",".join("d." + item for item in SUMMARY.split(","))
    return rows(db, f"""SELECT {columns},p.name AS patient_name FROM documents d JOIN patients p ON p.id=d.patient_id
                    WHERE {predicate} ORDER BY d.created DESC LIMIT ? OFFSET ?""", (*args, *page(data)))


def permitted_document(db, user, key):
    d = scoped_record(db, user, "documents", key)
    if user["role"] not in STAFF and d["status"] != "verified" and d["author"] != user["id"]:
        raise Problem(404, "Document not found")
    return d


def parse_pdf(content):
    binary = shutil.which("pdftotext")
    if not binary:
        raise Problem(503, "Local PDF extraction requires pdftotext")
    with tempfile.TemporaryDirectory(prefix="caresentinel-") as folder:
        source = Path(folder) / "input.pdf"
        source.write_bytes(content)
        try:
            result = subprocess.run([binary, "-q", "-f", "1", "-l", "20", "-enc", "UTF-8", str(source), "-"],
                                    capture_output=True, timeout=8, check=True)
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
            raise Problem(422, "PDF text could not be extracted") from None
    return result.stdout[:400_000].decode("utf-8", errors="replace").split("\f")[:20]


def extract(db, user, key):
    allow(user, WRITERS)
    doc = permitted_document(db, user, key)
    if doc["status"] == "verified":
        raise Problem(409, "This document is already verified")
    pages = parse_pdf(doc["content"]) if doc["media_type"] == "application/pdf" else [doc["content"].decode("utf-8")]
    retained = [{"page": i, "text": page_text.strip()[:10000]} for i, page_text in enumerate(pages, 1) if page_text.strip()]
    if not retained:
        raise Problem(422, "No text was available. OCR is unavailable in this installation.")
    db.execute("UPDATE documents SET status='extracted',pages=? WHERE id=?", (encode(retained), key))
    event(db, user, "document.extracted", key, doc["patient_id"])
    return {"id": key, "status": "extracted", "pages": retained}


def detail(db, user, key):
    doc = permitted_document(db, user, key)
    return {**{name: doc[name] for name in SUMMARY.split(",")},
            "pages": json.loads(doc["pages"]) if doc["pages"] else []}


def verify(db, user, key, data):
    allow(user, {"doctor"})
    doc = permitted_document(db, user, key)
    if doc["status"] != "extracted":
        raise Problem(409, "Extract the document before verification")
    db.execute("UPDATE documents SET status='verified',verified_by=?,verified_at=?,verification_note=? WHERE id=?",
               (user["id"], stamp(), string(data, "notes", 2000), key))
    event(db, user, "document.verified", key, doc["patient_id"])
    return detail(db, user, key)


def query(db, user, data):
    allow(user, WRITERS)
    p = patient(db, user, string(data, "patient_id", 64))
    terms = set(re.findall(r"[\w-]{3,}", string(data, "question", 500).lower())) - {
        "the", "has", "what", "which", "were", "patient", "this", "does", "have", "and", "for", "about"}
    args = (p["hospital_id"], p["id"])
    record_queries = [
        ("record", "SELECT id,title,detail FROM records WHERE hospital_id=? AND patient_id=? ORDER BY effective DESC LIMIT 120"),
        ("task", "SELECT id,title,status || ' ' || COALESCE(outcome,'') AS detail FROM tasks WHERE hospital_id=? AND patient_id=? ORDER BY created DESC LIMIT 120"),
        ("alert", "SELECT id,category AS title,explanation AS detail FROM alerts WHERE hospital_id=? AND patient_id=? ORDER BY created DESC LIMIT 120"),
        ("observation", "SELECT id,metric AS title,CAST(value AS TEXT) || ' ' || unit || ' ' || effective AS detail FROM observations WHERE hospital_id=? AND patient_id=? ORDER BY effective DESC LIMIT 120"),
    ]
    passages = []
    for kind, sql in record_queries:
        for item in rows(db, sql, args):
            passages.append({"source_type": kind, "source_id": item["id"], "title": item["title"], "excerpt": item["detail"][:400]})
    for doc in rows(db, """SELECT id,name,pages FROM documents WHERE hospital_id=? AND patient_id=?
                           AND status='verified' ORDER BY verified_at DESC LIMIT 20""", args):
        for page_content in json.loads(doc["pages"]):
            for text in re.split(r"\n{2,}|(?<=\.)\s+", page_content["text"]):
                if text.strip():
                    passages.append({"source_type": "document", "source_id": doc["id"], "page": page_content["page"],
                                     "title": doc["name"], "excerpt": text.strip()[:400]})

    def score(passage):
        words = set(re.findall(r"[\w-]{3,}", (passage["title"] + " " + passage["excerpt"]).lower()))
        return len(terms & words)

    matches = [item for item in sorted(passages, key=score, reverse=True)[:5] if score(item)]
    event(db, user, "assistant.retrieved", p["id"], p["id"])
    return {"mode": "extractive", "status": "evidence_found" if matches else "unavailable",
            "answer": "Review the matching source excerpts." if matches else "Supporting information is unavailable in the retrieved patient record.",
            "sources": matches}
