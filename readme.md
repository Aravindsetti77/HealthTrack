Markdown
# HealthTrack

HealthTrack is a patient symptom tracker built with **FastAPI**, **PostgreSQL**, and **Chart.js**. Patients log symptoms under their `patient_id` in a Letterboxd-inspired diary interface, inspect their logs chronologically, and view severity trends over time.

---

## Why I Designed It Like Letterboxd

Most symptom trackers look like dry hospital intake forms, which makes people stop logging after a day or two. I modeled the UI and workflow after how I log movies on Letterboxd—fast, dark-mode, and easy to scan at a glance:

* **Quick diary modal:** Click **+ Log Symptom**, enter the `patient_id` and symptom note, tap a severity score from `1` to `10`, optionally pick an earlier date/time, and save.
* **Consistent severity colors:** `1–3` (mild) is green, `4–6` (moderate) is amber, and `7–10` (severe) is red—both on the diary badges and on the plotted points in the line chart so spikes stand out immediately.
* **Patient ID switcher:** Load any patient's diary (`PT-101`, `PT-102`, or a new `patient_id`) right from the top bar without login friction.

---

## External Database Setup (Neon PostgreSQL)

I used **Neon** for a hosted PostgreSQL database so symptom logs persist outside local files without running a local Postgres server.

1. Create a free project on [Neon](https://neon.tech) and copy the connection string.
2. Create a `.env` file in the root folder (already in `.gitignore`):

```env
DATABASE_URL=postgresql://<user>:<password>@<host>/<dbname>?sslmode=require
```
On startup, init_db() creates the symptom_logs table if it does not exist yet and seeds sample entries for PT-101 and PT-102 when the table is empty.

Running Locally
Create and activate a virtual environment:

Bash
python -m venv .venv
Windows (CMD): .venv\Scripts\activate.bat

Windows (PowerShell): .venv\Scripts\Activate.ps1

macOS / Linux: source .venv/bin/activate

Install dependencies and run the tests:

Bash
pip install -r requirements.txt
pytest -v
Start the server:

Bash
uvicorn main:app --reload
Open http://127.0.0.1:8000 in your browser.

Key Decisions & Trade-offs
Pure-Python Postgres driver (pg8000) + manual validation: I hit pydantic-core Rust wheel build issues in my local environment, so I validated inputs directly in validate_symptom_payload() in main.py and used pg8000. It still rejects blank strings, bool values, and out-of-range severities (< 1 or > 10) with 422 errors while keeping installation dependency-light.

Plain SQL over an ORM: With a single symptom_logs table, parameterized SQL in main.py is easier to read, debug, and walk through than setting up ORM models and migrations.

Diary feed vs. chart ordering: GET /api/symptoms/{patient_id} returns logs sorted by timestamp so the line chart plots left-to-right chronologically, while the diary table reverses the display order so the newest entry sits at the top.

Mocked database in tests: test_main.py swaps get_db() with an in-memory fake cursor/connection so running pytest checks timestamp sorting and 422 validation without touching live Neon data.

Scope boundaries: Per the brief, user authentication, live server deployment, and external health system integrations were intentionally omitted.

Files
Plaintext
healthtrack/
├── main.py           # FastAPI endpoints, input validation, and PostgreSQL queries
├── static/
│   └── index.html    # Letterboxd-inspired diary UI, error banners, and Chart.js graph
├── test_main.py      # Pytest suite for sorting and validation edge cases
├── requirements.txt
├── .gitignore
└── README.md
AI Usage
I used Gemini as a coding assistant while building and refining this project:

Where I used it: Troubleshooting a pydantic-core wheel build error and a pytest 9 plugin mismatch, refactoring @app.on_event("startup") to FastAPI's lifespan handler.

What I changed and verified myself: Created the initial FastAPI + HTML/Chart.js structure,switched to plain Python validation and pg8000 so the project installs cleanly , removed unused schema and authentication code to stick strictly to the brief, unified the 1–3 / 4–6 / 7–10 color mapping between the chart dots and diary pills, and verified both pytest -v and the live UI (including error banners when stopping the server).