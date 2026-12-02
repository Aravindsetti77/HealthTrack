# HealthTrack

A patient symptom diary and trend-tracking web app built with **FastAPI**, **PostgreSQL** (`pg8000`), **Chart.js**, and a **Letterboxd-inspired** dark interface. Each patient has their own `patient_id` account, logs symptoms over time, sees their severity trend across a unified color scale (`1–3` mild, `4–6` moderate, `7–10` severe), and gets clear feedback when inputs are invalid or requests fail.

---

## Why Letterboxd for a Symptom Tracker

Logging health notes usually feels like filling out a clunky medical form, which makes people stop after two days. Letterboxd makes tracking habits effortless through three patterns that carry straight into symptom logging:

* **Diary-first logging:** A quick "+ Log Symptom" modal with a `1–10` rating selector, optional backdated timestamp, and short clinical note rather than a wall of fields.
* **Scannable diary feed + trend line:** Date badges and color-coded severity pills in the log feed paired with a chronological line chart so spikes or recovery patterns stand out immediately.
* **Personal account space:** Each patient logs in with their own `patient_id` and password so entries stay scoped to that patient's diary.

---

## External Database Setup (Neon PostgreSQL)

1. Create a free project on [Neon](https://neon.tech) (or use another PostgreSQL instance).
2. Copy your PostgreSQL connection string from the project dashboard.
3. Create a `.env` file in the project root (do not commit `.env` to Git):

```env
DATABASE_URL=postgresql://<user>:<password>@<host>/<dbname>?sslmode=require

```

On first startup, `main.py` creates the `patients` and `symptom_logs` tables automatically and seeds two sample accounts (`PT-101` and `PT-102`, password `demo1234` for both) if `patients` is empty.

---

## Setup & Run Locally

```bash
python -m venv .venv

```

Activate the virtual environment:

* **Windows (Command Prompt):** `.venv\Scripts\activate.bat`
* **Windows (PowerShell):** `.venv\Scripts\Activate.ps1`
* **macOS / Linux:** `source .venv/bin/activate`

Install dependencies and run tests:

```bash
pip install -r requirements.txt
pytest -v

```

Start the server:

```bash
uvicorn main:app --reload

```

Open `http://127.0.0.1:8000`, sign in with `PT-101` / `demo1234` (or register a new Patient ID), and log symptoms.

---

## Key Decisions & Trade-offs

* **Pure-Python PostgreSQL driver (`pg8000`) + plain Python validation:** Avoids `pydantic-core` Rust compilation issues in restricted or mismatched local Python environments while still enforcing non-empty text, severity bounds (`1–10`), `bool` rejection, UTC timestamp normalization, and `422` validation responses.
* **Parameterized SQL queries instead of a heavy ORM:** Keeps queries explicit, easy to inspect during a code walkthrough, and direct against PostgreSQL (`RETURNING`, `CHECK (severity BETWEEN 1 AND 10)`, foreign keys on `patient_id`).
* **Consistent severity color scale across UI and chart:** Both the diary badges and Chart.js points use the same `1–3` green (`#00e054`), `4–6` amber (`#ff8000`), and `7–10` red (`#ee3322`) mapping so a high-severity point never looks misleading on the graph.
* **Mocked DB in `test_main.py`:** Tests registration/login, chronological `GET /api/symptoms/{patient_id}` sorting, empty description rejection, and out-of-range severity checks without touching live external database rows.
* **Out-of-scope items intentionally left out:** Production deployment, EHR/external health system integrations, and multi-factor/external auth providers were left out per the assessment brief.

---

## Project Structure

```text
healthtrack/
├── main.py           # FastAPI routes, auth/session helpers, validation, PostgreSQL queries
├── static/
│   └── index.html    # Letterboxd-inspired login/diary UI, error banners, Chart.js graph
├── test_main.py      # Automated API & validation tests
├── requirements.txt
├── .env              # Local secrets (gitignored)
├── .gitignore
└── README.md

```

---

## AI Usage

* **Tools used:** Gemini / AI coding assistant during project scaffolding, debugging, and documentation drafting.
* **What AI helped with:** Generating initial FastAPI/frontend structure, troubleshooting environment/test warnings (`pytest` fixture mismatch and FastAPI `lifespan`), aligning severity colors across the chart and diary UI, and drafting this `README.md`.
* **What I verified and changed:** Switched request validation to plain Python in `main.py` to remove the `pydantic-core` build dependency, removed unused files like `schemas.py`, reviewed and simplified helper logic so it matches how I explain the code on camera, and ran `pytest -v` plus manual UI/error-banner checks against the running app.

```
