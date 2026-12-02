"""
Pydantic Schemas
=================
Strict request and response models for all API endpoints.
"""

from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


# ── Authentication ───────────────────────────────────────────

class LoginRequest(BaseModel):
    """Firebase ID token login request."""

    id_token: str = Field(..., min_length=10, description="Firebase ID token from client-side auth")


class DynamicLoginRequest(BaseModel):
    """Dynamic unified login request."""

    id: str = Field(..., min_length=1, max_length=64, description="Student ID, Faculty ID, or admin")
    password: str = Field(..., min_length=1, max_length=128, description="User password")


class ChangePasswordRequest(BaseModel):
    """Authenticated user password change request."""

    model_config = ConfigDict(populate_by_name=True)

    current_password: str = Field(..., min_length=1, max_length=128, alias="currentPassword")
    new_password: str = Field(..., min_length=6, max_length=128, alias="newPassword")


class LoginResponse(BaseModel):
    """Login response with user details, role, and signed JWT."""

    model_config = ConfigDict(populate_by_name=True)

    uid: str
    email: str = ""
    name: str
    role: str
    token: str
    expires_in: Optional[int] = Field(default=None, alias="expiresIn")
    registration_number: Optional[str] = Field(default=None, alias="registrationNumber")
    department: Optional[str] = None
    branch: Optional[str] = None
    semester: Optional[str] = None


class UserProfile(BaseModel):
    """Sanitized user profile."""

    model_config = ConfigDict(populate_by_name=True)

    uid: str
    email: str = ""
    name: str
    role: str
    registration_number: Optional[str] = Field(default=None, alias="registrationNumber")
    department: Optional[str] = None
    branch: Optional[str] = None
    semester: Optional[str] = None


# ── Students ─────────────────────────────────────────────────

class StudentCreate(BaseModel):
    """Request body for creating a new student."""

    model_config = ConfigDict(populate_by_name=True)

    registration_number: str = Field(..., alias="registrationNumber", min_length=7, max_length=8)
    name: str = Field(..., min_length=1, max_length=120)
    branch: str = Field(default="IoT & Automation", max_length=100)
    semester: str = Field(default="5th", max_length=32)
    email: str = Field(default="", max_length=160)
    photo_url: str = Field(default="", alias="photoURL", max_length=500)
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)


class StudentUpdate(BaseModel):
    """Request body for updating a student."""

    model_config = ConfigDict(populate_by_name=True)

    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    branch: Optional[str] = Field(default=None, max_length=100)
    semester: Optional[str] = Field(default=None, max_length=32)
    email: Optional[str] = Field(default=None, max_length=160)
    photo_url: Optional[str] = Field(default=None, alias="photoURL", max_length=500)
    is_active: Optional[bool] = Field(default=None, alias="isActive")


class ProfessorUpdate(BaseModel):
    """Request body for updating a professor."""

    model_config = ConfigDict(populate_by_name=True)

    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    department: Optional[str] = Field(default=None, max_length=100)
    assigned_classes: Optional[int] = Field(default=None, alias="assignedClasses", ge=0, le=500)
    is_active: Optional[bool] = Field(default=None, alias="isActive")


# ── Subjects ─────────────────────────────────────────────────

class SubjectCreate(BaseModel):
    """Request body for creating a new subject or scheduled class."""

    model_config = ConfigDict(populate_by_name=True)

    subject_id: Optional[str] = Field(default=None, alias="subjectId", max_length=24)
    subject_name: str = Field(..., alias="subjectName", min_length=2, max_length=150)
    teacher_id: Optional[str] = Field(default=None, alias="teacherId", max_length=32)
    topic: str = Field(default="", max_length=250)
    class_date: Optional[str] = Field(default=None, alias="classDate", max_length=20)
    start_time: Optional[str] = Field(default=None, alias="startTime", max_length=10)
    end_time: Optional[str] = Field(default=None, alias="endTime", max_length=10)


class SubjectUpdate(BaseModel):
    """Request body for updating a subject or scheduled class."""

    model_config = ConfigDict(populate_by_name=True)

    subject_name: Optional[str] = Field(default=None, alias="subjectName", min_length=2, max_length=150)
    teacher_id: Optional[str] = Field(default=None, alias="teacherId", min_length=1, max_length=32)
    topic: Optional[str] = Field(default=None, max_length=250)
    class_date: Optional[str] = Field(default=None, alias="classDate", max_length=20)
    start_time: Optional[str] = Field(default=None, alias="startTime", max_length=10)
    end_time: Optional[str] = Field(default=None, alias="endTime", max_length=10)


# ── Attendance ───────────────────────────────────────────────

class AttendanceStartRequest(BaseModel):
    """Request body to start an attendance session."""

    model_config = ConfigDict(populate_by_name=True)

    subject_id: str = Field(..., alias="subjectId", min_length=2, max_length=24)
    duration_minutes: Optional[int] = Field(default=None, alias="durationMinutes", ge=1, le=180)


class AttendanceStopRequest(BaseModel):
    """Request body to stop an attendance session."""

    model_config = ConfigDict(populate_by_name=True)

    session_id: Optional[str] = Field(default=None, alias="sessionId", max_length=128)


class ManualMarkRequest(BaseModel):
    """Request body to manually mark a student's attendance."""

    model_config = ConfigDict(populate_by_name=True)

    registration_number: str = Field(..., alias="registrationNumber", min_length=5, max_length=12)
    subject_id: str = Field(..., alias="subjectId", min_length=2, max_length=24)
    session_id: Optional[str] = Field(default=None, alias="sessionId", max_length=128)
    status: Literal["present", "late", "absent"] = "present"


class AttendanceSubmitRecord(BaseModel):
    """Individual student record included in session finalization."""

    model_config = ConfigDict(populate_by_name=True)

    registration_number: Optional[str] = Field(default=None, alias="registrationNumber")
    student_id: Optional[str] = Field(default=None, alias="studentId")
    name: Optional[str] = Field(default=None)
    status: Literal["present", "late", "absent"] = "present"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    time: Optional[str] = None


class AttendanceSubmitRequest(BaseModel):
    """Request body to finalize and commit an attendance session."""

    model_config = ConfigDict(populate_by_name=True)

    session_id: Optional[str] = Field(default=None, alias="sessionId", max_length=128)
    subject_id: str = Field(..., alias="subjectId", min_length=2, max_length=24)
    records: List[AttendanceSubmitRecord] = Field(default_factory=list)
    mark_absent_remaining: bool = Field(default=False, alias="markAbsentRemaining")


class RecognizeFrameBase64Request(BaseModel):
    """Optional JSON payload for serverless frame recognition."""

    model_config = ConfigDict(populate_by_name=True)

    session_id: Optional[str] = Field(default=None, alias="sessionId", max_length=128)
    frame_base64: str = Field(..., alias="frameBase64", min_length=16)


# ── General ──────────────────────────────────────────────────

class MessageResponse(BaseModel):
    """Generic message response."""

    message: str
    success: bool = True
