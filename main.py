from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
import secrets
import ssl
from urllib.parse import urlparse
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import pg8000.dbapi

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATABASE_URL = os.getenv("DATABASE_URL", "")

# simple in-memory token -> patient_id map for active sessions
ACTIVE_SESSIONS = {}

app = FastAPI(title="HealthTrack")
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def get_db():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set in .env")

    parsed = urlparse(DATABASE_URL)
    ssl_ctx = ssl.create_default_context()

    return pg8000.dbapi.connect(
        user=parsed.username,
        password=parsed.password,
        host=parsed.hostname,
        port=parsed.port or 5432,
        database=parsed.path.lstrip("/"),
        ssl_context=ssl_ctx,
    )


def hash_password(password, salt=None):
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()
    return f"{salt}${digest}"


def verify_password(password, stored_hash):
    if "$" not in stored_hash:
        return False
    salt, _ = stored_hash.split("$", 1)
    return secrets.compare_digest(hash_password(password, salt), stored_hash)


def init_db(seed=True):
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS patients (
                patient_id VARCHAR(64) PRIMARY KEY,
                full_name VARCHAR(120) NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS symptom_logs (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(64) NOT NULL REFERENCES patients(patient_id) ON DELETE CASCADE,
                symptom_description TEXT NOT NULL,
                severity INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 10),
                timestamp TIMESTAMPTZ NOT NULL
            )
            """
        )

        # seed two demo patients if the database is empty
        if seed:
            cur.execute("SELECT COUNT(*) FROM patients")
            if cur.fetchone()[0] == 0:
                demo_pass = hash_password("demo1234")
                cur.execute(
                    "INSERT INTO patients (patient_id, full_name, password_hash) VALUES (%s, %s, %s)",
                    ("PT-101", "Aarav Sharma", demo_pass),
                )
                cur.execute(
                    "INSERT INTO patients (patient_id, full_name, password_hash) VALUES (%s, %s, %s)",
                    ("PT-102", "Meera Nair", demo_pass),
                )

                now = datetime.now(timezone.utc)
                sample_logs = [
                    ("PT-101", "Frontal headache after long screen session", 7, now - timedelta(days=5)),
                    ("PT-101", "Mild tension headache and eye strain", 5, now - timedelta(days=3)),
                    ("PT-101", "Much better today, slight dullness", 2, now - timedelta(days=1)),
                    ("PT-102", "Shortness of breath climbing stairs", 6, now - timedelta(days=4)),
                    ("PT-102", "Chest tightness after brisk evening walk", 8, now - timedelta(days=2)),
                ]
                for pid, desc, sev, ts in sample_logs:
                    cur.execute(
                        """
                        INSERT INTO symptom_logs (patient_id, symptom_description, severity, timestamp)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (pid, desc, sev, ts),
                    )
        conn.commit()
    finally:
        cur.close()
        conn.close()


def get_logged_in_patient(authorization):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Please log in first")
    token = authorization.split(" ", 1)[1].strip()
    patient_id = ACTIVE_SESSIONS.get(token)
    if not patient_id:
        raise HTTPException(status_code=401, detail="Session expired. Please log in again")
    return patient_id


def validate_symptom_payload(body, patient_id):
    if not isinstance(body, dict):
        return None, "Request body must be a JSON object"

    raw_desc = body.get("symptom_description")
    if not isinstance(raw_desc, str) or not raw_desc.strip():
        return None, "Symptom description cannot be empty"
    symptom_description = raw_desc.strip()[:500]

    raw_sev = body.get("severity")
    if isinstance(raw_sev, bool) or not isinstance(raw_sev, int):
        return None, "Severity must be a whole number from 1 to 10"
    if raw_sev < 1 or raw_sev > 10:
        return None, "Severity must be between 1 and 10"

    raw_ts = body.get("timestamp")
    if raw_ts is None or raw_ts == "":
        ts = datetime.now(timezone.utc)
    elif isinstance(raw_ts, str):
        try:
            parsed = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
        except ValueError:
            return None, "Invalid timestamp format"
        ts = parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    else:
        return None, "Timestamp must be an ISO string"

    return {
        "patient_id": patient_id,
        "symptom_description": symptom_description,
        "severity": raw_sev,
        "timestamp": ts,
    }, None


@app.on_event("startup")
def startup():
    init_db(seed=True)


@app.get("/")
def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/register", status_code=201)
async def register_patient(request: Request):
    body = await request.json()
    pid = str(body.get("patient_id", "")).strip().upper()
    full_name = str(body.get("full_name", "")).strip()
    password = str(body.get("password", ""))

    if not pid or len(pid) > 64:
        return JSONResponse(status_code=422, content={"detail": "Patient ID is required (max 64 chars)"})
    if not full_name:
        return JSONResponse(status_code=422, content={"detail": "Full name is required"})
    if len(password) < 4:
        return JSONResponse(status_code=422, content={"detail": "Password must be at least 4 characters"})

    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute("SELECT patient_id FROM patients WHERE patient_id = %s", (pid,))
        if cur.fetchone():
            return JSONResponse(status_code=409, content={"detail": "That Patient ID is already registered"})

        cur.execute(
            "INSERT INTO patients (patient_id, full_name, password_hash) VALUES (%s, %s, %s)",
            (pid, full_name, hash_password(password)),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()

    token = secrets.token_urlsafe(24)
    ACTIVE_SESSIONS[token] = pid
    return {"token": token, "patient_id": pid, "full_name": full_name}


@app.post("/api/login")
async def login_patient(request: Request):
    body = await request.json()
    pid = str(body.get("patient_id", "")).strip().upper()
    password = str(body.get("password", ""))

    if not pid or not password:
        return JSONResponse(status_code=422, content={"detail": "Patient ID and password are required"})

    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute("SELECT patient_id, full_name, password_hash FROM patients WHERE patient_id = %s", (pid,))
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    if not row or not verify_password(password, row[2]):
        return JSONResponse(status_code=401, content={"detail": "Invalid Patient ID or password"})

    token = secrets.token_urlsafe(24)
    ACTIVE_SESSIONS[token] = row[0]
    return {"token": token, "patient_id": row[0], "full_name": row[1]}


@app.post("/api/logout")
def logout_patient(authorization: str = Header(default=None)):
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        ACTIVE_SESSIONS.pop(token, None)
    return {"status": "logged_out"}


@app.post("/api/symptoms", status_code=201)
async def add_symptom(request: Request, authorization: str = Header(default=None)):
    patient_id = get_logged_in_patient(authorization)
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=422, content={"detail": "Invalid JSON payload"})

    cleaned, err = validate_symptom_payload(body, patient_id)
    if err:
        return JSONResponse(status_code=422, content={"detail": err})

    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO symptom_logs (patient_id, symptom_description, severity, timestamp)
            VALUES (%s, %s, %s, %s)
            RETURNING id, patient_id, symptom_description, severity, timestamp
            """,
            (
                cleaned["patient_id"],
                cleaned["symptom_description"],
                cleaned["severity"],
                cleaned["timestamp"],
            ),
        )
        row = cur.fetchone()
        conn.commit()
    except Exception:
        conn.rollback()
        raise HTTPException(status_code=500, detail="Database error while saving symptom log")
    finally:
        cur.close()
        conn.close()

    return {
        "id": row[0],
        "patient_id": row[1],
        "symptom_description": row[2],
        "severity": row[3],
        "timestamp": row[4].isoformat() if hasattr(row[4], "isoformat") else str(row[4]),
    }


@app.get("/api/symptoms/{patient_id}")
def list_symptoms(
    patient_id: str,
    order: str = Query(default="asc"),
    authorization: str = Header(default=None),
):
    logged_in_pid = get_logged_in_patient(authorization)
    pid = patient_id.strip().upper()
    if pid != logged_in_pid:
        raise HTTPException(status_code=403, detail="You can only view your own symptom diary")
    if order not in ("asc", "desc"):
        raise HTTPException(status_code=400, detail="Order must be asc or desc")

    sort_dir = "ASC" if order == "asc" else "DESC"

    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            f"""
            SELECT id, patient_id, symptom_description, severity, timestamp
            FROM symptom_logs
            WHERE patient_id = %s
            ORDER BY timestamp {sort_dir}, id {sort_dir}
            """,
            (pid,),
        )
        rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    return [
        {
            "id": r[0],
            "patient_id": r[1],
            "symptom_description": r[2],
            "severity": r[3],
            "timestamp": r[4].isoformat() if hasattr(r[4], "isoformat") else str(r[4]),
        }
        for r in rows
    ]