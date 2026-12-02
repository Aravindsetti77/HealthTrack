from fastapi.testclient import TestClient
import pytest

import main


class FakeCursor:
    def __init__(self, store):
        self.store = store
        self._rows = []

    def execute(self, sql, params=()):
        q = " ".join(sql.split())
        if q.startswith("INSERT INTO symptom_logs"):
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
    store = {"logs": []}
    monkeypatch.setattr(main, "get_db", lambda: FakeConn(store))


client = TestClient(main.app)


def test_post_and_get_sorted_by_time():
    r1 = client.post(
        "/api/symptoms",
        json={
            "patient_id": "PT-500",
            "symptom_description": "Afternoon dizziness",
            "severity": 6,
            "timestamp": "2026-12-01T15:00:00Z",
        },
    )
    r2 = client.post(
        "/api/symptoms",
        json={
            "patient_id": "PT-500",
            "symptom_description": "Morning dizziness",
            "severity": 4,
            "timestamp": "2026-12-01T09:00:00Z",
        },
    )

    assert r1.status_code == 201
    assert r2.status_code == 201

    res = client.get("/api/symptoms/PT-500?order=asc")
    assert res.status_code == 200
    logs = res.json()
    assert len(logs) == 2
    assert logs[0]["symptom_description"] == "Morning dizziness"
    assert logs[1]["symptom_description"] == "Afternoon dizziness"


@pytest.mark.parametrize("bad_desc", ["", "   "])
def test_blank_description_rejected(bad_desc):
    res = client.post(
        "/api/symptoms",
        json={
            "patient_id": "PT-500",
            "symptom_description": bad_desc,
            "severity": 5,
        },
    )
    assert res.status_code == 422


@pytest.mark.parametrize("bad_val", [0, -1, 11, 15, True, "high"])
def test_severity_out_of_range(bad_val):
    res = client.post(
        "/api/symptoms",
        json={
            "patient_id": "PT-500",
            "symptom_description": "Fatigue",
            "severity": bad_val,
        },
    )
    assert res.status_code == 422


def test_unknown_patient_returns_empty_list():
    res = client.get("/api/symptoms/UNKNOWN-ID")
    assert res.status_code == 200
    assert res.json() == []