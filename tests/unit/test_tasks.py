"""Unit tests for geoprospect/api/tasks.py — dispatch and cancel logic."""
import threading
from unittest.mock import patch, MagicMock

import pytest

from geoprospect.api import tasks as tasks_mod
from geoprospect.api.tasks import cancel_job, dispatch_job


def _reset_tasks():
    """Reset shared module state between tests."""
    with tasks_mod._lock:
        tasks_mod._cancel_flags.clear()
    # Drain semaphore to exactly 1 permit
    while tasks_mod._semaphore.acquire(blocking=False):
        pass
    tasks_mod._semaphore.release()


@pytest.fixture(autouse=True)
def clean_state():
    _reset_tasks()
    yield
    _reset_tasks()


# ---------------------------------------------------------------------------
# cancel_job
# ---------------------------------------------------------------------------

def test_cancel_job_returns_false_for_unknown_id():
    assert cancel_job("no-such-id") is False


def test_cancel_job_signals_existing_event():
    event = threading.Event()
    with tasks_mod._lock:
        tasks_mod._cancel_flags["abc"] = event
    result = cancel_job("abc")
    assert result is True
    assert event.is_set()


# ---------------------------------------------------------------------------
# dispatch_job — queued path (lines 20-21)
# ---------------------------------------------------------------------------

def test_dispatch_job_pushes_queued_when_semaphore_busy():
    """When the semaphore is already held, dispatch_job should push a 'queued' event."""
    # Take the semaphore before dispatch so it appears busy
    tasks_mod._semaphore.acquire()

    pushed = []

    def fake_push(job_id, stage, status, message=None):
        pushed.append({"job_id": job_id, "stage": stage, "status": status})

    def fake_run_job(*args, **kwargs):
        pass  # don't actually run the pipeline

    with patch("geoprospect.api.progress.push", side_effect=fake_push), \
         patch("geoprospect.api.worker.run_job", side_effect=fake_run_job):
        # Run dispatch in background since it will block waiting for semaphore
        t = threading.Thread(target=dispatch_job, args=("j1", "{}", "/tmp"))
        t.start()
        # Give the thread time to hit the queued push
        import time; time.sleep(0.05)
        tasks_mod._semaphore.release()  # let it proceed
        t.join(timeout=2)

    queued_events = [e for e in pushed if e["status"] == "queued"]
    assert len(queued_events) >= 1
    assert queued_events[0]["job_id"] == "j1"


# ---------------------------------------------------------------------------
# dispatch_job — cancelled before run path (lines 24-27)
# ---------------------------------------------------------------------------

def test_dispatch_job_cancelled_before_running():
    """A job cancelled while waiting for the semaphore should exit without calling run_job."""
    # Take the semaphore so dispatch blocks
    tasks_mod._semaphore.acquire()

    run_job_called = []

    def fake_push(*args, **kwargs):
        pass

    def fake_run_job(*args, **kwargs):
        run_job_called.append(True)

    with patch("geoprospect.api.progress.push", side_effect=fake_push), \
         patch("geoprospect.api.worker.run_job", side_effect=fake_run_job):
        t = threading.Thread(target=dispatch_job, args=("j2", "{}", "/tmp"))
        t.start()
        import time; time.sleep(0.05)
        # Cancel the job while it's waiting
        cancel_job("j2")
        tasks_mod._semaphore.release()
        t.join(timeout=2)

    assert run_job_called == [], "run_job should NOT be called when job is cancelled"
