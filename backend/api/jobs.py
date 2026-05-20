"""Jobs API: poll for live job status."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from models import User
from services import auth as auth_service
from services import jobs as jobs_service

router = APIRouter()


@router.get("/jobs/{job_id}")
def get_job(job_id: str, user: User = Depends(auth_service.require_user)) -> dict:
    job = jobs_service.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=404, detail="Job not found")
    return job.to_dict()
