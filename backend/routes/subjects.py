"""
Subject Routes
===============
API endpoints for subject catalog & teacher assignment management.
"""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query

from backend.models.schemas import MessageResponse, SubjectCreate, SubjectUpdate
from backend.services.auth_service import require_role, verify_firebase_token
from backend.services.subject_service import SubjectService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/subjects", tags=["Subjects"])


@router.get("", include_in_schema=False)
@router.get("/")
async def get_all_subjects(
    teacher_id: Optional[str] = Query(None, alias="teacherId"),
    user=Depends(verify_firebase_token),
):
    """Get all subjects, optionally filtered by teacherId."""
    subjects = SubjectService.get_all(teacher_id=teacher_id)
    return {"success": True, "subjects": subjects, "total": len(subjects)}


@router.get("/{subject_id}")
async def get_subject(
    subject_id: str,
    user=Depends(verify_firebase_token),
):
    """Get a single subject by ID."""
    subject = SubjectService.get_by_id(subject_id)
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    return {"success": True, "subject": subject}


@router.post("", include_in_schema=False)
@router.post("/")
async def create_subject(
    subject: SubjectCreate,
    user=Depends(require_role("teacher")),
):
    """Create a new subject or scheduled class (admins assign any professor; teachers create for themselves)."""
    payload = subject.model_dump(by_alias=True)
    if user["role"] != "admin":
        payload["teacherId"] = user.get("registrationNumber") or user["uid"]
    try:
        result = SubjectService.create(payload)
        return {"success": True, "message": "Class created successfully", "subject": result}
    except ValueError as exc:
        msg = str(exc)
        if "does not exist" in msg:
            status = 404
        elif "already exists" in msg:
            status = 409
        else:
            status = 400
        raise HTTPException(status_code=status, detail=msg)


@router.put("/{subject_id}")
async def update_subject(
    subject_id: str,
    body: SubjectUpdate,
    user=Depends(require_role("admin")),
):
    """Update a subject's name or assigned teacher (admin only)."""
    try:
        result = SubjectService.update(subject_id, body.model_dump(by_alias=True, exclude_none=True))
        return {"success": True, "message": "Subject updated", "subject": result}
    except ValueError as exc:
        status = 404 if "not found" in str(exc) or "does not exist" in str(exc) else 400
        raise HTTPException(status_code=status, detail=str(exc))


@router.delete("/{subject_id}")
async def delete_subject(
    subject_id: str,
    user=Depends(require_role("teacher")),
):
    """Delete a subject/class (admins can delete any; teachers can delete only their own)."""
    existing = SubjectService.get_by_id(subject_id)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Subject {subject_id} not found")
    if user["role"] != "admin":
        teacher_id = user.get("registrationNumber") or user["uid"]
        if existing.get("teacherId") not in {teacher_id, user.get("uid")}:
            raise HTTPException(status_code=403, detail="You can only delete your own classes.")
    SubjectService.delete(subject_id)
    return MessageResponse(message=f"Subject {subject_id} deleted")
