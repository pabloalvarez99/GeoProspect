"""Extra coverage for deps.py SSE auth paths and progress route."""
import pytest
from geoprospect.api.models import Job
from geoprospect.api import progress as prog
from geoprospect.api import auth as auth_module


def test_sse_rejects_no_token(client):
    """SSE endpoint returns 401 with no token at all."""
    resp = client.get("/api/jobs/any-id/progress")
    assert resp.status_code == 401


def test_sse_rejects_invalid_token(client):
    """SSE endpoint returns 401 with a malformed JWT."""
    resp = client.get("/api/jobs/any-id/progress?token=not.a.real.token")
    assert resp.status_code == 401


def test_sse_rejects_invalid_bearer_token(client, auth_headers):
    """SSE endpoint returns 401 with a bad Bearer token in header."""
    resp = client.get(
        "/api/jobs/any-id/progress",
        headers={"Authorization": "Bearer invalid.jwt.value"},
    )
    assert resp.status_code == 401


def test_sse_404_for_missing_job(client, auth_headers):
    """Progress endpoint returns 404 when job does not exist."""
    token = auth_headers["Authorization"].split(" ")[1]
    resp = client.get(f"/api/jobs/nonexistent-uuid/progress?token={token}")
    assert resp.status_code == 404


def test_get_jobs_invalid_bearer_token(client):
    """get_current_user raises 401 on malformed JWT (lines 35-36 deps.py)."""
    resp = client.get("/api/jobs", headers={"Authorization": "Bearer not.a.valid.jwt"})
    assert resp.status_code == 401


def test_get_jobs_token_unknown_user(client):
    """get_current_user raises 401 when decoded user doesn't exist in DB (line 39)."""
    ghost_token = auth_module.create_access_token("ghost-user-nobody")
    resp = client.get("/api/jobs", headers={"Authorization": f"Bearer {ghost_token}"})
    assert resp.status_code == 401


def test_sse_token_unknown_user(client):
    """get_current_user_sse raises 401 when decoded user doesn't exist (line 62)."""
    ghost_token = auth_module.create_access_token("ghost-user-nobody")
    resp = client.get(f"/api/jobs/any-id/progress?token={ghost_token}")
    assert resp.status_code == 401


def test_sse_via_query_param_token(client, auth_headers, db_session):
    """SSE endpoint accepts ?token= query param and streams events."""
    token = auth_headers["Authorization"].split(" ")[1]
    import json

    # Create a job in terminal state so the SSE generator exits immediately
    job = Job(name="sse-cov", config="{}", data_dir="/tmp/sse-cov")
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    prog.push(job.id, "pipeline", "complete")
    try:
        with client.stream("GET", f"/api/jobs/{job.id}/progress?token={token}") as r:
            assert r.status_code == 200
    finally:
        prog.clear(job.id)
