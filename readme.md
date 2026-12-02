# HealthTrack

HealthTrack is a patient symptom tracker I built with **FastAPI**, **PostgreSQL**, and **Chart.js**. Each patient gets their own `patient_id` login, logs symptoms over time in a Letterboxd-inspired diary interface, and sees how their severity changes across a line chart and chronological log feed.

---

## Why I Designed It Like Letterboxd

Most symptom trackers look like dry hospital intake forms, which is the main reason people stop logging after a day or two. I wanted something closer to how I log movies on Letterboxd—fast, dark-mode, and easy to scan at a glance:

* **Quick diary modal:** Click **+ Log Symptom**, type what happened, tap a severity score from `1` to `10`, optionally pick an earlier date/time, and save.
* **Consistent severity colors:** `1–3` (mild) is green, `4–6` (moderate) is amber, and `7–10` (severe) is red—both on the diary badges and on the plotted points in the line chart so spikes stand out right away.
* **Patient-scoped diary:** You sign in or register with your own `patient_id` so your entries stay tied to your account.

---

## External Database Setup (Neon PostgreSQL)

I used **Neon** for a hosted PostgreSQL database so data persists outside local files without running a local Postgres server.

1. Created a database on neon and copied the connection string.
2. Created a `.env` file in the root folder (already in `.gitignore`):

```env
DATABASE_URL=postgresql://<user>:<password>@<host>/<dbname>?sslmode=require

```

When the app starts up, `init_db()` creates the `patients` and `symptom_logs` tables if they don't exist yet and seeds two demo accounts (`PT-101` and `PT-102`, password `demo1234` for both) on an empty database so you can test right away.

---

## Running Locally

Create and activate a virtual environment:

```bash
python -m venv .venv

```

* **Windows (CMD):** `.venv\Scripts\activate.bat`
* **Windows (PowerShell):** `.venv\Scripts\Activate.ps1`
* **macOS / Linux:** `source .venv/bin/activate`

Install dependencies and run the test suite:

```bash
pip install -r requirements.txt
pytest -v

```

Start the server:

```bash
uvicorn main:app --reload

```

Open `http://127.0.0.1:8000`, hit **Auto-fill** (`PT-101` / `demo1234`) or register a new `patient_id`, and start logging entries.

---

## Key Decisions & Trade-offs

* **Pure-Python Postgres driver (`pg8000`) + manual validation:** I hit `pydantic-core` Rust wheel build issues in my local environment, so instead of fighting compiler toolchains, I validated inputs directly in `validate_symptom_payload()` in `main.py` and used `pg8000`. It still rejects blank strings, `bool` values, and out-of-range severities (`< 1` or `> 10`) with `422` errors, and keeps the setup dependency-light.
* **Plain SQL over an ORM:** With only two tables (`patients` and `symptom_logs`), writing parameterized SQL directly in `main.py` is easier to read, debug, and walk through than setting up SQLAlchemy models and migrations.
* **Diary feed vs. chart ordering:** `GET /api/symptoms/{patient_id}` returns logs sorted by `timestamp` so the line chart plots left-to-right chronologically, while the diary table below reverses the display order so your newest entry sits at the top.
* **Mocked database in tests:** `test_main.py` swaps `get_db()` with an in-memory fake cursor/connection so running `pytest` verifies auth, timestamp sorting, and `422` input validation without polluting the live Neon database.
* **Scope boundaries:** Per the brief, I skipped production deployment, external EHR integrations, and third-party OAuth providers.

---

## Files

```text
healthtrack/
├── main.py           # FastAPI endpoints, session tokens, input validation, PostgreSQL queries
├── static/
│   └── index.html    # Login/register view, diary feed, error banners, and Chart.js graph
├── test_main.py      # Pytest suite for auth, sorting, and validation edge cases
├── requirements.txt
├── .gitignore
└── README.md

```

---

## AI Usage

I used **Gemini** as a coding assistant while building and refining this project:

* **Where I used it:** Scaffolding the initial FastAPI + HTML/Chart.js structure, debugging a `pydantic-core` wheel build error and a `pytest` 9 plugin mismatch, refactoring `@app.on_event("startup")` to FastAPI's `lifespan` handler, and tightening up this README.
* **What I changed and verified myself:** I switched to plain Python validation and `pg8000` so the project installs cleanly without Rust build tools, removed unused schema files, unified the `1–3` / `4–6` / `7–10` color mapping between the chart dots and diary pills after noticing the graph looked all green, and tested both `pytest -v` and the live UI (including simulated network failure banners when stopping the server).

```