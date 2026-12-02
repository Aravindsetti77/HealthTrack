from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from schemas import SymptomCreate, SymptomResponse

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


@app.on_event("startup")
def startup():
    init_db(seed=True)


@app.get("/")
def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/symptoms", response_model=SymptomResponse, status_code=201)
def add_symptom(data: SymptomCreate):
    ts = data.timestamp or datetime.now(timezone.utc)
    ts_str = ts.isoformat()

    conn = get_db()
    try:
        cur = conn.execute(
            "INSERT INTO symptom_logs (patient_id, symptom_description, severity, timestamp) VALUES (?, ?, ?, ?)",
            (data.patient_id, data.symptom_description, data.severity, ts_str),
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

    return SymptomResponse(**dict(row))


@app.get("/api/symptoms/{patient_id}", response_model=list[SymptomResponse])
def list_symptoms(patient_id: str, order: str = Query(default="asc")):
    pid = patient_id.strip()
    if not pid:
        raise HTTPException(status_code=400, detail="Patient ID is required")
    if order not in ("asc", "desc"):
        raise HTTPException(status_code=400, detail="Order must be asc or desc")

    sort_dir = "ASC" if order == "asc" else "DESC"

    conn = get_db()
    try:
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

    return [SymptomResponse(**dict(r)) for r in rows]