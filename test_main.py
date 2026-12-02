from datetime import datetime
from fastapi.testclient import TestClient
import pytest

import main


class FakeCursor:
    def __init__(self, store):
        self.store = store
        self._rows = []

    def execute(self, sql, params=()):
        q = " ".join(sql.split())
        if q.startswith("SELECT patient_id FROM patients"):
            pid = params[0]
            self._rows = [(pid,)] if pid in self.store["patients"] else []
        elif q.startswith("INSERT INTO patients"):
            pid, name, pw_hash = params
            self.store["patients"][pid] = (pid, name, pw_hash)
        elif q.startswith("SELECT patient_id, full_name, password_hash FROM patients"):
            pid = params[0]
            self._rows = [self.store["patients"][pid]] if pid in self.store["patients"] else []
        elif q.startswith("INSERT INTO symptom_logs"):
            pid, desc, sev, ts = params
            new_id = len(self.store["logs"]) + 1
            row = (new_id, pid, desc, sev, ts)
            self.store["logs"].append(row)
            self._rows = [row]
        elif q.startswith("SELECT id, patient_id, symptom_description, severity, timestamp FROM symptom_logs"):
            pid = params[0]
            matching = [r for r in self.store["logs"] if r[1] == pid]
            reverse = "DESC" in q
            matching.sort(key=lambda r: (r[4], r[0]), reverse=reverse)
            self._rows = matching

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def close(self):
        pass


class FakeConn:
    def __init__(self, store):
        self.store = store

    def cursor(self):
        return FakeCursor(self.store)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


@pytest.fixture(autouse=True)
def mock_external_db(monkeypatch):
    store = {"patients": {}, "logs": []}
    main.ACTIVE_SESSIONS.clear()
    monkeypatch.setattr(main, "get_db", lambda: FakeConn(store))


client = TestClient(main.app)


def test_register_login_and_sorted_diary():
    reg = client.post(
        "/api/register",
        json={"patient_id": "PT-777", "full_name": "Rohan Das", "password": "pass123"},
    )
    assert reg.status_code == 201
    token = reg.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    client.post(
        "/api/symptoms",
        headers=headers,
        json={"symptom_description": "Evening migraine", "severity": 8, "timestamp": "2026-12-02T18:00:00Z"},
    )
    client.post(
        "/api/symptoms",
        headers=headers,
        json={"symptom_description": "Morning nausea", "severity": 4, "timestamp": "2026-12-02T08:00:00Z"},
    )

    res = client.get("/api/symptoms/PT-777?order=asc", headers=headers)
    assert res.status_code == 200
    logs = res.json()
    assert len(logs) == 2
    assert logs[0]["symptom_description"] == "Morning nausea"
    assert logs[1]["symptom_description"] == "Evening migraine"


def test_reject_invalid_severity_and_blank_text():
    reg = client.post(
        "/api/register",
        json={"patient_id": "PT-888", "full_name": "Test User", "password": "pass123"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['token']}"}

    bad_sev = client.post("/api/symptoms", headers=headers, json={"symptom_description": "Cough", "severity": 12})
    bad_txt = client.post("/api/symptoms", headers=headers, json={"symptom_description": "   ", "severity": 4})

    assert bad_sev.status_code == 422
    assert bad_txt.status_code == 422