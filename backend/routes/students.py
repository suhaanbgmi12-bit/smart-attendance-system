"""
Student Routes
===============
CRUD API endpoints for students with strict RBAC and IDOR checks.
"""

import logging
from fastapi import APIRouter, Depends, HTTPException

from backend.models.schemas import MessageResponse, StudentCreate, StudentUpdate
from backend.services.auth_service import require_role, verify_firebase_token
from backend.services.student_service import StudentService
from backend.utils.security import validate_registration_number

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/students", tags=["Students"])


@router.get("", include_in_schema=False)
@router.get("/")
async def get_all_students(
    user=Depends(require_role("teacher")),
):
    """Get all registered students (teachers & admins only)."""
    students = StudentService.get_all()
    return {"success": True, "students": students, "total": len(students)}


@router.get("/{registration_number}")
async def get_student(
    registration_number: str,
    user=Depends(verify_firebase_token),
):
    """Get a single student (teachers/admins or the student themselves)."""
    reg = validate_registration_number(registration_number, role="student")
    if user["role"] == "student":
        own_reg = user.get("registrationNumber") or user["uid"].removeprefix("student_")
        if reg != own_reg:
            raise HTTPException(status_code=403, detail="Access denied.")

    student = StudentService.get_by_id(reg)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return {"success": True, "student": student}


@router.post("", include_in_schema=False)
@router.post("/")
async def create_student(
    student: StudentCreate,
    user=Depends(require_role("admin")),
):
    """Create a new student record (admin only)."""
    try:
        result = StudentService.create(student.model_dump(by_alias=True))
        return {"success": True, "message": "Student created", "student": result}
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.put("/{registration_number}")
async def update_student(
    registration_number: str,
    student: StudentUpdate,
    user=Depends(require_role("admin")),
):
    """Update an existing student record (admin only)."""
    try:
        update_data = student.model_dump(by_alias=True, exclude_none=True)
        result = StudentService.update(registration_number, update_data)
        return {"success": True, "message": "Student updated", "student": result}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/{registration_number}")
async def delete_student(
    registration_number: str,
    user=Depends(require_role("admin")),
):
    """Delete a student record (admin only)."""
    try:
        StudentService.delete(registration_number)
        return MessageResponse(message=f"Student {registration_number} deleted")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
