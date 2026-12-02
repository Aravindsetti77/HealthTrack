from fastapi.testclient import TestClient
import pytest

import main


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    # keep tests from touching healthtrack.db
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    main.init_db(seed=False)


client = TestClient(main.app)


def test_post_and_get_sorted_by_time():
    res_later = client.post(
        "/api/symptoms",
        json={
            "patient_id": "PT-500",
            "symptom_description": "Afternoon dizziness",
            "severity": 6,
            "timestamp": "2026-12-01T15:00:00Z",
        },
    )
    res_earlier = client.post(
        "/api/symptoms",
        json={
            "patient_id": "PT-500",
            "symptom_description": "Morning dizziness",
            "severity": 4,
            "timestamp": "2026-12-01T09:00:00Z",
        },
    )

    assert res_later.status_code == 201
    assert res_earlier.status_code == 201

    res = client.get("/api/symptoms/PT-500?order=asc")
    assert res.status_code == 200
    logs = res.json()
    assert len(logs) == 2
    assert logs[0]["symptom_description"] == "Morning dizziness"
    assert logs[1]["symptom_description"] == "Afternoon dizziness"


def test_blank_description_rejected():
    res = client.post(
        "/api/symptoms",
        json={
            "patient_id": "PT-500",
            "symptom_description": "   ",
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


def test_missing_patient_logs_empty():
    res = client.get("/api/symptoms/UNKNOWN-ID")
    assert res.status_code == 200
    assert res.json() == []