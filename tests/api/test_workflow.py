"""End-to-end: login -> create job -> get -> list -> delete."""
import pytest


MINIMAL_JOB = {
    "name": "workflow-test",
    "tile": "19JCH",
    "date": "2023-10-15",
    "bbox": [-71.5, -31.5, -70.0, -29.5],
    "ndvi_threshold": 0.3,
    "weight_iron": 0.4,
    "weight_clay": 0.35,
    "weight_density": 0.25,
    "score_threshold": 0.65,
    "top_n": 5,
    "min_area_ha": 1.0,
}


def test_health(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_config_endpoint(client):
    resp = client.get("/api/config")
    assert resp.status_code == 200
    data = resp.json()
    assert "default_bbox" in data
    assert "default_tile" in data
    assert "default_weights" in data


def test_full_job_lifecycle(client, auth_headers):
    # Create — route returns 201
    resp = client.post("/api/jobs", json=MINIMAL_JOB, headers=auth_headers)
    assert resp.status_code == 201
    job = resp.json()
    job_id = job["id"]
    assert job_id in job["data_dir"]  # UUID embedded in the path

    # Get
    resp = client.get(f"/api/jobs/{job_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == job_id

    # List
    resp = client.get("/api/jobs", headers=auth_headers)
    assert resp.status_code == 200
    ids = [j["id"] for j in resp.json()]
    assert job_id in ids

    # Delete — route returns 204 (no content)
    resp = client.delete(f"/api/jobs/{job_id}", headers=auth_headers)
    assert resp.status_code == 204

    # Verify gone
    resp = client.get(f"/api/jobs/{job_id}", headers=auth_headers)
    assert resp.status_code == 404


def test_unauthenticated_access_blocked(client):
    resp = client.get("/api/jobs")
    assert resp.status_code == 401
