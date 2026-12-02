from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import ssl
from urllib.parse import urlparse

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import pg8000.dbapi

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATABASE_URL = os.getenv("DATABASE_URL", "")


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


def init_db(seed=True):
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS symptom_logs (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(64) NOT NULL,
                symptom_description TEXT NOT NULL,
                severity INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 10),
                timestamp TIMESTAMPTZ NOT NULL
            )
            """
        )

        # seed two demo patients once so the UI has data on first load
        if seed:
            cur.execute("SELECT COUNT(*) FROM symptom_logs")
            if cur.fetchone()[0] == 0:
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


def validate_symptom_payload(body):
    if not isinstance(body, dict):
        return None, "Request body must be a JSON object"

    raw_pid = body.get("patient_id")
    if not isinstance(raw_pid, str) or not raw_pid.strip():
        return None, "Patient ID cannot be empty"
    patient_id = raw_pid.strip().upper()[:64]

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


@asynccontextmanager
async def lifespan(app_instance):
    init_db(seed=True)
    yield


app = FastAPI(title="HealthTrack", lifespan=lifespan)
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/symptoms", status_code=201)
async def add_symptom(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=422, content={"detail": "Invalid JSON payload"})

    cleaned, err = validate_symptom_payload(body)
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
def list_symptoms(patient_id: str, order: str = Query(default="asc")):
    pid = patient_id.strip().upper()
    if not pid:
        raise HTTPException(status_code=400, detail="Patient ID is required")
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