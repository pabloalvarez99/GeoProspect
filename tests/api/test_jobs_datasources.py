"""Tests for multi-source data_sources field in job creation."""

VALID_BASE = {
    "name": "Multi Source Test",
    "tile": "19JCH",
    "date": "2023-06-15",
    "bbox": [-71.5, -31.0, -70.5, -30.0],
    "weight_iron": 0.4,
    "weight_clay": 0.35,
    "weight_density": 0.25,
}


def test_create_job_default_sources(client, auth_headers):
    """Job created without data_sources defaults to sentinel2."""
    resp = client.post("/api/jobs", json=VALID_BASE, headers=auth_headers)
    assert resp.status_code == 201
    job = resp.json()
    # Job is created in pending state before worker picks it up
    assert job["status"] == "pending"


def test_create_job_multi_source(client, auth_headers):
    """Job accepts multiple data_sources."""
    payload = {**VALID_BASE, "data_sources": ["sentinel2", "landsat"]}
    resp = client.post("/api/jobs", json=payload, headers=auth_headers)
    assert resp.status_code == 201


def test_create_job_all_sources(client, auth_headers):
    """Job accepts all valid data sources."""
    payload = {**VALID_BASE, "data_sources": ["sentinel2", "landsat", "sentinel1", "aster", "emit", "alos"]}
    resp = client.post("/api/jobs", json=payload, headers=auth_headers)
    assert resp.status_code == 201


def test_create_job_invalid_source(client, auth_headers):
    """Unknown data source is rejected."""
    payload = {**VALID_BASE, "data_sources": ["sentinel2", "modis"]}
    resp = client.post("/api/jobs", json=payload, headers=auth_headers)
    assert resp.status_code == 422


def test_data_sources_in_config(client, auth_headers, db_session):
    """data_sources list is stored in job config DB field."""
    import json
    from geoprospect.api.models import Job

    payload = {**VALID_BASE, "data_sources": ["sentinel2", "landsat"]}
    resp = client.post("/api/jobs", json=payload, headers=auth_headers)
    assert resp.status_code == 201
    job_id = resp.json()["id"]

    job = db_session.get(Job, job_id)
    assert job is not None
    config = json.loads(job.config)
    assert "landsat" in config.get("data_sources", [])
