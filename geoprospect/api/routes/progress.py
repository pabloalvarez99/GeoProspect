import asyncio
import json
from fastapi import APIRouter, Depends, HTTPException
from sse_starlette.sse import EventSourceResponse
from sqlalchemy.orm import Session

from geoprospect.api.deps import get_db, get_current_user_sse as get_current_user
from geoprospect.api.models import Job, User
from geoprospect.api import progress as prog

router = APIRouter(prefix="/api/jobs", tags=["progress"])


@router.get("/{job_id}/progress")
async def job_progress(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_generator():
        idx = 0
        while True:
            events = prog.get_events(job_id)
            while idx < len(events):
                yield {"data": json.dumps(events[idx])}
                if events[idx].get("status") in ("complete", "failed") and events[idx].get("stage") == "pipeline":
                    return
                idx += 1
            # Also stop if job reached terminal state in DB but no more events
            db.refresh(job)
            if job.status in ("complete", "failed") and idx >= len(prog.get_events(job_id)):
                yield {"data": json.dumps({"stage": "pipeline", "status": job.status})}
                return
            await asyncio.sleep(0.5)

    return EventSourceResponse(event_generator())
