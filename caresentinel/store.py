"""Storage, authentication and patient scope for the local research platform."""

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

STAFF = {"admin", "doctor", "nurse", "coordinator"}
ROLES = STAFF | {"patient", "caregiver", "researcher"}


class Problem(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


def stamp(value=None):
    return (value or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="microseconds")


def instant(value, name):
    try:
        result = datetime.fromisoformat(value)
        if result.tzinfo is not None and 1900 <= result.year <= 2200:
            return result.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        pass
    raise Problem(422, f"{name} must be a timestamp with a timezone")


def uid():
    return str(uuid.uuid4())


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


def string(data, key, maximum=250, required=True):
    value = data.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or "\x00" in value:
        raise Problem(422, f"{key} must be text of 1–{maximum} characters")
    return value.strip()


def choice(data, key, options):
    value = data.get(key)
    if not isinstance(value, str) or value not in options:
        raise Problem(422, f"Unsupported {key}")
    return value


def integer(data, key, minimum, maximum, default=None):
    value = data.get(key, default)
    if type(value) is not int or not minimum <= value <= maximum:
        raise Problem(422, f"{key} must be an integer between {minimum} and {maximum}")
    return value


def exact_bool(data, key, default=False):
    value = data.get(key, default)
    if type(value) is not bool:
        raise Problem(422, f"{key} must be boolean")
    return value


class Store:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        descriptor = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(descriptor)
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def migrate(self):
        db = self.connect()
        try:
            db.execute("PRAGMA journal_mode=WAL")
        finally:
            db.close()
        with self.transaction(write=True) as db:
            db.execute("CREATE TABLE IF NOT EXISTS migrations(version TEXT PRIMARY KEY)")
            for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
                if row(db, "SELECT version FROM migrations WHERE version=?", (path.name,)):
                    continue
                statement = ""
                for line in path.read_text().splitlines(keepends=True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        db.execute(statement)
                        statement = ""
                if statement.strip():
                    raise RuntimeError(f"Incomplete migration {path.name}")
                db.execute("INSERT INTO migrations VALUES (?)", (path.name,))

    @contextmanager
    def transaction(self, write=False):
        db = self.connect()
        try:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()


def row(db, sql, args=()):
    result = db.execute(sql, args).fetchone()
    return dict(result) if result else None


def rows(db, sql, args=()):
    return [dict(result) for result in db.execute(sql, args)]


def allow(user, roles):
    if user["role"] not in roles:
        raise Problem(403, "Your role cannot perform this action")


def scope(user, alias="p"):
    values = [user["hospital_id"]]
    predicate = f"{alias}.hospital_id=?"
    if user["role"] != "admin":
        predicate += (
            f" AND EXISTS (SELECT 1 FROM access a WHERE a.hospital_id={alias}.hospital_id"
            f" AND a.patient_id={alias}.id AND a.user_id=?)"
        )
        values.append(user["id"])
    if user["role"] == "researcher":
        predicate += " AND 0=1"
    return predicate, values


def patient(db, user, patient_id):
    predicate, args = scope(user)
    result = row(db, f"SELECT p.* FROM patients p WHERE {predicate} AND p.id=?", (*args, patient_id))
    if not result:
        raise Problem(404, "Patient record not found")
    return result


def scoped_record(db, user, table, key):
    predicate, args = scope(user)
    result = row(db, f"""SELECT r.* FROM {table} r JOIN patients p
                 ON p.id=r.patient_id AND p.hospital_id=r.hospital_id WHERE {predicate} AND r.id=?""",
                 (*args, key))
    if not result:
        raise Problem(404, "Record not found")
    return result


def audit(db, hospital, actor, action, target, patient_id=None, when=None):
    when = when or stamp()
    last = row(db, "SELECT hash FROM audit WHERE hospital_id=? ORDER BY seq DESC LIMIT 1", (hospital,))
    prior = last["hash"] if last else ""
    fields = (hospital, actor, patient_id, action, target, when, prior)
    digest = hashlib.sha256(encode(fields).encode()).hexdigest()
    db.execute("""INSERT INTO audit(hospital_id,user_id,patient_id,action,target,created,prior_hash,hash)
               VALUES(?,?,?,?,?,?,?,?)""", (*fields, digest))


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=64 << 20)
    return f"{salt}:{key.hex()}"


DUMMY_PASSWORD = password_hash(secrets.token_hex(24))


def create_user(db, hospital, username, password, role):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._@+-]{2,119}", username) or len(password) < 12:
        raise Problem(422, "Use a lowercase username and a password of at least 12 characters")
    if row(db, "SELECT 1 FROM users WHERE username=?", (username,)):
        raise Problem(409, "Username is already registered")
    key = uid()
    db.execute("INSERT INTO users VALUES(?,?,?,?,?)", (key, hospital, username, password_hash(password), role))
    return {"id": key, "username": username, "role": role}


def login(db, username, password):
    user = row(db, "SELECT * FROM users WHERE username=?", (username.lower(),))
    expected = user["password_hash"] if user else DUMMY_PASSWORD
    valid = hmac.compare_digest(expected, password_hash(password, expected.split(":")[0]))
    if not (valid and user):
        raise Problem(401, "Invalid username or password")
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires<=?", (stamp(),))
    db.execute("INSERT INTO sessions VALUES(?,?,?)",
               (session_key(token), user["id"], stamp(datetime.now(timezone.utc) + timedelta(hours=8))))
    audit(db, user["hospital_id"], user["id"], "session.login", user["id"])
    return public_user(user), token


def session_key(token):
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate(db, token):
    if not token or len(token) > 100:
        raise Problem(401, "Sign in to continue")
    user = row(db, """SELECT u.id,u.hospital_id,u.username,u.role,h.name AS hospital,h.synthetic
               FROM sessions s JOIN users u ON u.id=s.user_id JOIN hospitals h ON h.id=u.hospital_id
               WHERE s.token_hash=? AND s.expires>?""", (session_key(token), stamp()))
    if not user:
        raise Problem(401, "Session expired or invalid")
    return user


def public_user(user):
    return {key: user[key] for key in ("id", "hospital_id", "username", "role")}


def birth_date(data):
    value = string(data, "birth_date", 10, required=False)
    if value:
        try:
            result = date.fromisoformat(value)
            if not date(1900, 1, 1) <= result <= datetime.now(timezone.utc).date():
                raise ValueError
            return result.isoformat()
        except ValueError:
            raise Problem(422, "birth_date must be a valid date") from None
    return None
