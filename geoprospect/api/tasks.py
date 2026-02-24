"""Thin task dispatch — breaks circular import between routes and worker."""
from __future__ import annotations


def dispatch_job(job_id: str, config_json: str, data_dir: str) -> None:
    """Import worker lazily at call time to avoid circular imports."""
    from geoprospect.api.worker import run_job
    run_job(job_id, config_json, data_dir)
