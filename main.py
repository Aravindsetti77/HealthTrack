from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "healthtrack.db"
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="HealthTrack")
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(seed=True):
    conn = get_db()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS symptom_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT NOT NULL,
                symptom_description TEXT NOT NULL,
                severity INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 10),
                timestamp TEXT NOT NULL
            )
            """
        )
        if seed:
            existing = conn.execute("SELECT COUNT(*) FROM symptom_logs").fetchone()[0]
            if existing == 0:
                now = datetime.now(timezone.utc)
                rows = [
                    ("PT-101", "Headache after staring at screen all afternoon", 7, (now - timedelta(days=5)).isoformat()),
                    ("PT-101", "Mild headache and tired eyes", 5, (now - timedelta(days=3)).isoformat()),
                    ("PT-101", "Almost gone, just slight dullness", 2, (now - timedelta(days=1)).isoformat()),
                    ("PT-102", "Short of breath climbing stairs", 6, (now - timedelta(days=4)).isoformat()),
                    ("PT-102", "Chest felt tight on walk", 8, (now - timedelta(days=2)).isoformat()),
                ]
                conn.executemany(
                    "INSERT INTO symptom_logs (patient_id, symptom_description, severity, timestamp) VALUES (?, ?, ?, ?)",
                    rows,
                )
        conn.commit()
    finally:
        conn.close()


def validate_symptom_payload(body):
    if not isinstance(body, dict):
        return None, "Request body must be a JSON object"

    raw_pid = body.get("patient_id")
    if not isinstance(raw_pid, str) or not raw_pid.strip():
        return None, "Patient ID cannot be empty"
    patient_id = raw_pid.strip()[:100]

    raw_desc = body.get("symptom_description")
    if not isinstance(raw_desc, str) or not raw_desc.strip():
        return None, "Symptom description cannot be empty"
    symptom_description = raw_desc.strip()[:500]

    raw_sev = body.get("severity")
    # bool is a subclass of int in Python, so reject True/False explicitly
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
        if parsed.tzinfo is None:
            ts = parsed.replace(tzinfo=timezone.utc)
        else:
            ts = parsed.astimezone(timezone.utc)
    else:
        return None, "Timestamp must be an ISO string"

    return {
        "patient_id": patient_id,
        "symptom_description": symptom_description,
        "severity": raw_sev,
        "timestamp": ts.isoformat(),
    }, None


@app.on_event("startup")
def startup():
    init_db(seed=True)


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
    try:
        cur = conn.execute(
            "INSERT INTO symptom_logs (patient_id, symptom_description, severity, timestamp) VALUES (?, ?, ?, ?)",
            (
                cleaned["patient_id"],
                cleaned["symptom_description"],
                cleaned["severity"],
                cleaned["timestamp"],
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, patient_id, symptom_description, severity, timestamp FROM symptom_logs WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
    except sqlite3.Error:
        raise HTTPException(status_code=500, detail="Failed to save symptom log")
    finally:
        conn.close()

    return dict(row)


@app.get("/api/symptoms/{patient_id}")
def list_symptoms(patient_id: str, order: str = Query(default="asc")):
    pid = patient_id.strip()
    if not pid:
        raise HTTPException(status_code=400, detail="Patient ID is required")
    if order not in ("asc", "desc"):
        raise HTTPException(status_code=400, detail="Order must be asc or desc")

    sort_dir = "ASC" if order == "asc" else "DESC"

    conn = get_db()
    try:
        # sort by actual timestamp rather than raw string order
        rows = conn.execute(
            f"""
            SELECT id, patient_id, symptom_description, severity, timestamp
            FROM symptom_logs
            WHERE patient_id = ?
            ORDER BY datetime(timestamp) {sort_dir}, id {sort_dir}
            """,
            (pid,),
        ).fetchall()
    except sqlite3.Error:
        raise HTTPException(status_code=500, detail="Failed to load symptom logs")
    finally:
        conn.close()

    return [dict(r) for r in rows]