"""
Attendance Routes
==================
Serverless-compatible API endpoints for:
- Starting/stopping/submitting sessions (multi-session + overlapping-class safe)
- Stateless HTTP frame recognition (AWS Lambda + API Gateway compatible)
- Manual overrides & history / stats / CSV export with strict RBAC & IDOR protection
"""

import asyncio
import base64
import logging
from typing import Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse

from backend.config import settings
from backend.models.schemas import (
    AttendanceStartRequest,
    AttendanceStopRequest,
    AttendanceSubmitRequest,
    ManualMarkRequest,
    RecognizeFrameBase64Request,
)
from backend.services.attendance_service import attendance_service
from backend.services.auth_service import require_role, verify_firebase_token
from backend.services.repository import repo
from backend.utils.helpers import export_attendance_csv, parse_date
from backend.utils.security import sanitize_filename_part, validate_registration_number

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/attendance", tags=["Attendance"])


@router.post("/start")
async def start_attendance(
    body: AttendanceStartRequest,
    user=Depends(require_role("teacher")),
):
    """Start a new attendance session for a subject."""
    try:
        loop = asyncio.get_running_loop()
        session = attendance_service.start_session(
            subject_id=body.subject_id,
            teacher_user=user,
            duration_minutes=body.duration_minutes,
            event_loop=loop,
        )
        return {
            "success": True,
            "message": "Attendance session started",
            "session": session,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Failed to start attendance: {exc}")
        raise HTTPException(
            status_code=500,
            detail=str(exc) if settings.DEBUG else "Failed to start attendance session.",
        )


@router.post("/stop")
async def stop_attendance(
    body: Optional[AttendanceStopRequest] = Body(default=None),
    user=Depends(require_role("teacher")),
):
    """Stop an active attendance session."""
    try:
        session_id = body.session_id if body else None
        result = attendance_service.stop_session(teacher_user=user, session_id=session_id)
        return {
            "success": True,
            "message": "Attendance session stopped",
            "data": result,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Failed to stop attendance: {exc}")
        raise HTTPException(
            status_code=500,
            detail=str(exc) if settings.DEBUG else "Failed to stop attendance session.",
        )


@router.post("/recognize-frame")
async def recognize_frame_upload(
    file: UploadFile = File(...),
    sessionId: Optional[str] = Form(default=None),
    includeAnnotated: bool = Form(default=False),
    user=Depends(require_role("teacher")),
):
    """
    Stateless HTTP endpoint for live browser webcam frame recognition.
    Designed for AWS Lambda + API Gateway HTTP API (no persistent WebSocket required).
    """
    frame_bytes = await file.read()
    if not frame_bytes:
        raise HTTPException(status_code=400, detail="Empty frame payload.")
    return await attendance_service.process_frame_bytes(
        frame_bytes=frame_bytes,
        teacher_user=user,
        session_id=sessionId,
        include_annotated_frame=includeAnnotated,
    )


@router.post("/recognize-frame-json")
async def recognize_frame_json(
    body: RecognizeFrameBase64Request,
    user=Depends(require_role("teacher")),
):
    """Alternative JSON base64 frame recognition endpoint."""
    raw = body.frame_base64.split(",", 1)[-1]
    try:
        frame_bytes = base64.b64decode(raw, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid base64 image payload.")

    return await attendance_service.process_frame_bytes(
        frame_bytes=frame_bytes,
        teacher_user=user,
        session_id=body.session_id,
        include_annotated_frame=False,
    )


@router.post("/mark-manual")
async def mark_student_manual(
    body: ManualMarkRequest,
    user=Depends(require_role("teacher")),
):
    """Manually mark a student's attendance in an unfinalized session."""
    result = attendance_service.mark_manual(
        registration_number=body.registration_number,
        subject_id=body.subject_id,
        teacher_user=user,
        session_id=body.session_id,
        status=body.status,
    )
    return {
        "success": True,
        "message": f"Successfully marked {result['student']['name']} ({result['student']['registrationNumber']}) {body.status}.",
        **result,
    }


@router.post("/session/submit")
async def submit_attendance_session(
    body: AttendanceSubmitRequest,
    user=Depends(require_role("teacher")),
):
    """Idempotently finalize an attendance session and update professor lecture metrics."""
    records_payload = [r.model_dump(by_alias=True) for r in body.records]
    result = attendance_service.submit_session(
        subject_id=body.subject_id,
        records=records_payload,
        teacher_user=user,
        session_id=body.session_id,
        mark_absent_remaining=body.mark_absent_remaining,
    )
    return {
        "success": True,
        "message": f"Attendance finalized! {result['markedCount']} student(s) marked present.",
        **result,
    }


@router.get("/status")
async def get_session_status(
    session_id: Optional[str] = Query(None, alias="sessionId"),
    user=Depends(require_role("teacher")),
):
    """Get current attendance session status (scoped to requesting teacher or specified sessionId)."""
    return attendance_service.get_active_session_for_user(user, session_id=session_id)


@router.get("/history")
async def get_attendance_history(
    subject_id: Optional[str] = Query(None, alias="subjectId"),
    student_id: Optional[str] = Query(None, alias="studentId"),
    date: Optional[str] = Query(None),
    session_id: Optional[str] = Query(None, alias="sessionId"),
    user=Depends(verify_firebase_token),
):
    """
    Get attendance history records with filters.
    Students are strictly restricted to viewing only their own records (IDOR prevention).
    """
    if date:
        try:
            parse_date(date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date format. Expected YYYY-MM-DD.")

    if user["role"] == "student":
        student_id = user.get("registrationNumber") or user["uid"].removeprefix("student_")

    records = attendance_service.get_history(
        subject_id=subject_id,
        student_id=student_id,
        date=date,
        session_id=session_id,
    )
    return {"success": True, "records": records, "total": len(records)}


@router.get("/sessions")
async def get_sessions(
    subject_id: Optional[str] = Query(None, alias="subjectId"),
    teacher_id: Optional[str] = Query(None, alias="teacherId"),
    user=Depends(require_role("teacher")),
):
    """Get attendance sessions (teachers see their own; admins can query any teacher)."""
    effective_teacher_id = (
        teacher_id
        if user["role"] == "admin"
        else (user.get("registrationNumber") or user["uid"])
    )
    sessions = attendance_service.get_sessions(
        teacher_id=effective_teacher_id,
        subject_id=subject_id,
    )
    return {"success": True, "sessions": sessions}


@router.get("/stats/{student_id}")
async def get_student_stats(
    student_id: str,
    user=Depends(verify_firebase_token),
):
    """
    Get attendance statistics for a student.
    Students can only inspect their own statistics.
    """
    reg = validate_registration_number(student_id, role="student")
    if user["role"] == "student":
        own_reg = user.get("registrationNumber") or user["uid"].removeprefix("student_")
        if reg != own_reg:
            raise HTTPException(
                status_code=403,
                detail="Access denied. Students can only view their own attendance statistics.",
            )

    stats = attendance_service.get_student_attendance_stats(reg)
    return {"success": True, "stats": stats}


@router.get("/export")
async def export_attendance(
    subject_id: Optional[str] = Query(None, alias="subjectId"),
    date: Optional[str] = Query(None),
    session_id: Optional[str] = Query(None, alias="sessionId"),
    user=Depends(require_role("teacher")),
):
    """Export attendance records as a formula-injection-safe CSV file."""
    if date:
        try:
            parse_date(date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date format. Expected YYYY-MM-DD.")

    records = attendance_service.get_history(
        subject_id=subject_id,
        date=date,
        session_id=session_id,
    )
    csv_content = export_attendance_csv(records)
    safe_date = sanitize_filename_part(date or "all")
    filename = f"attendance_{safe_date}.csv"

    return StreamingResponse(
        iter([csv_content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/professor-stats/{teacher_id}")
async def get_professor_stats(
    teacher_id: str,
    user=Depends(require_role("teacher")),
):
    """Get assigned and completed classes for a professor (owner or admin only)."""
    cleaned_tid = teacher_id.strip()
    own_tid = user.get("registrationNumber") or user["uid"]
    if user["role"] != "admin" and cleaned_tid not in {own_tid, user["uid"]}:
        raise HTTPException(
            status_code=403,
            detail="Access denied. You can only view your own faculty statistics.",
        )
    stats = repo.get_professor_stats(cleaned_tid)
    return {"success": True, "stats": stats}
