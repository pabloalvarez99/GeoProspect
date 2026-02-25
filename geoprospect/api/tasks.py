"""Thin task dispatch — breaks circular import between routes and worker."""
from __future__ import annotations
import threading

_semaphore = threading.Semaphore(1)
_cancel_flags: dict[str, threading.Event] = {}
_lock = threading.Lock()


def dispatch_job(job_id: str, config_json: str, data_dir: str) -> None:
    """Enqueue job; waits for semaphore (1 job at a time), then runs it."""
    from geoprospect.api import progress as prog

    cancel = threading.Event()
    with _lock:
        _cancel_flags[job_id] = cancel

    # Acquire semaphore — push queued status if something is already running
    if not _semaphore.acquire(blocking=False):
        prog.push(job_id, "pipeline", "queued", message="Waiting for current job to finish")
        _semaphore.acquire()  # Block until previous job completes

    if cancel.is_set():
        _semaphore.release()
        with _lock:
            _cancel_flags.pop(job_id, None)
        return

    try:
        from geoprospect.api.worker import run_job
        run_job(job_id, config_json, data_dir, cancel)
    finally:
        _semaphore.release()
        with _lock:
            _cancel_flags.pop(job_id, None)


def cancel_job(job_id: str) -> bool:
    """Signal a queued or running job to cancel. Returns True if found."""
    with _lock:
        event = _cancel_flags.get(job_id)
        if event:
            event.set()
            return True
    return False
