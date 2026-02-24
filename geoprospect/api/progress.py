"""Thread-safe SSE event store. Worker pushes; SSE generator polls."""
import threading
from collections import defaultdict

_events: dict[str, list[dict]] = defaultdict(list)
_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)


def push(job_id: str, stage: str, status: str, message: str = "") -> None:
    event = {"stage": stage, "status": status, "message": message}
    with _locks[job_id]:
        _events[job_id].append(event)


def get_events(job_id: str) -> list[dict]:
    with _locks[job_id]:
        return list(_events[job_id])


def clear(job_id: str) -> None:
    with _locks[job_id]:
        _events[job_id].clear()
