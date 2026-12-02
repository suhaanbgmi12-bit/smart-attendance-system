"""
Admin Routes
=============
Strictly protected endpoints (role='admin') for user lifecycle management,
face photo upload & embedding training, and subject administration.
"""

import logging
import shutil
from pathlib import Path
from typing import List

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from backend.config import settings
from backend.models.schemas import ProfessorUpdate, StudentUpdate
from backend.services.attendance_service import attendance_service
from backend.services.auth_service import require_role
from backend.services.repository import repo
from backend.services.student_service import StudentService
from backend.utils.security import (
    hash_password,
    safe_resolve_under,
    sanitize_user_dict,
    validate_password_strength,
    validate_registration_number,
)

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/api/admin",
    tags=["Admin"],
    dependencies=[Depends(require_role("admin"))],
)

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
BLOCKED_UPLOAD_MIMES = {"text/html", "application/javascript", "text/javascript", "image/svg+xml"}


async def _validate_and_train_photos(
    reg_clean: str,
    photos: List[UploadFile],
) -> tuple[int, bool, str]:
    """Validate uploaded images, save to writable dataset dir, and compute averaged embedding."""
    if len(photos) > settings.MAX_UPLOAD_FILES:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum {settings.MAX_UPLOAD_FILES} photos allowed per upload.",
        )

    max_bytes = settings.MAX_UPLOAD_FILE_SIZE_MB * 1024 * 1024
    valid_buffers: List[tuple[str, bytes]] = []

    for idx, photo in enumerate(photos, start=1):
        if not photo or not photo.filename:
            continue
        ext = Path(photo.filename).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported image format '{ext}'. Allowed: .jpg, .jpeg, .png, .webp",
            )
        if photo.content_type and photo.content_type.lower() in BLOCKED_UPLOAD_MIMES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid content type '{photo.content_type}'.",
            )
        contents = await photo.read()
        if len(contents) == 0:
            raise HTTPException(status_code=400, detail=f"Uploaded file '{photo.filename}' is empty.")
        if len(contents) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Photo '{photo.filename}' exceeds {settings.MAX_UPLOAD_FILE_SIZE_MB}MB limit.",
            )
        # Verify real image bytes
        decoded = cv2.imdecode(np.frombuffer(contents, dtype=np.uint8), cv2.IMREAD_COLOR)
        if decoded is None:
            raise HTTPException(
                status_code=400,
                detail=f"File '{photo.filename}' is not a valid image.",
            )
        valid_buffers.append((f"{idx}{ext}", contents))

    if not valid_buffers:
        return 0, False, "No photos uploaded; face embedding not trained yet."

    dataset_dir = Path(settings.DATASET_DIR)
    student_dir = safe_resolve_under(dataset_dir, reg_clean)
    student_dir.mkdir(parents=True, exist_ok=True)

    for filename, contents in valid_buffers:
        dest = safe_resolve_under(student_dir, filename)
        with open(dest, "wb") as f:
            f.write(contents)

    saved_count = len(valid_buffers)
    has_embedding = False
    training_message = f"Saved {saved_count} photos."

    try:
        face_engine, recognizer = attendance_service.ensure_ai_ready()
        vectors = []
        for _, contents in valid_buffers:
            vec = face_engine.get_embedding_from_bytes(contents)
            if vec is not None:
                vectors.append(vec)

        if vectors:
            avg_emb = np.mean(vectors, axis=0)
            norm = np.linalg.norm(avg_emb)
            if norm > 0:
                avg_emb = (avg_emb / norm).astype(np.float32)

                # Cache .npy locally (best-effort; /tmp in Lambda)
                emb_dir = Path(settings.EMBEDDINGS_DIR)
                emb_dir.mkdir(parents=True, exist_ok=True)
                np.save(str(safe_resolve_under(emb_dir, f"{reg_clean}.npy")), avg_emb)

                # Persist embedding vector in shared DB so all Lambda instances sync it
                repo.save_embedding(reg_clean, avg_emb.tolist())
                recognizer.set_embedding(reg_clean, avg_emb)

                has_embedding = True
                training_message = (
                    f"Trained face embedding from {len(vectors)}/{saved_count} photos."
                )
        else:
            training_message = (
                f"Saved {saved_count} photos, but no clear face was detected for training."
            )
    except HTTPException:
        training_message = f"Saved {saved_count} photos. Face engine unavailable for instant training."
    except Exception as exc:
        logger.error(f"Embedding training error for {reg_clean}: {exc}")
        training_message = f"Saved {saved_count} photos, embedding training failed."

    return saved_count, has_embedding, training_message


@router.get("/users")
async def get_all_users():
    """Get sanitized directory of registered students, professors, and subjects."""
    try:
        students = StudentService.get_all()
        dataset_dir = Path(settings.DATASET_DIR)

        enriched_students = []
        for s in students:
            reg = str(s.get("registrationNumber", ""))
            photo_count = int(s.get("photoCount", 0))
            if reg:
                student_folder = dataset_dir / reg
                if student_folder.exists():
                    photo_count = max(
                        photo_count,
                        len([f for f in student_folder.iterdir() if f.is_file()]),
                    )
            enriched_students.append({
                **sanitize_user_dict(s),
                "photoCount": photo_count,
            })

        professors = [sanitize_user_dict(p) for p in repo.get_all_professors()]
        subjects = repo.get_all_subjects()

        return {
            "success": True,
            "students": enriched_students,
            "professors": professors,
            "subjects": subjects,
            "totalStudents": len(enriched_students),
            "totalProfessors": len(professors),
        }
    except Exception as exc:
        logger.exception(f"Error fetching users: {exc}")
        raise HTTPException(
            status_code=500,
            detail=str(exc) if settings.DEBUG else "Failed to load user directory.",
        )


@router.post("/add-student")
async def add_student(
    name: str = Form(...),
    registrationNumber: str = Form(...),
    password: str = Form(...),
    branch: str = Form(default="IoT & Automation"),
    semester: str = Form(default="5th"),
    email: str = Form(default=""),
    photos: List[UploadFile] = File(default=[]),
):
    """Register a new student with bcrypt-hashed password and optional face photo training."""
    reg_clean = validate_registration_number(registrationNumber, role="student")
    name_clean = name.strip()
    if not name_clean:
        raise HTTPException(status_code=400, detail="Student name cannot be empty.")

    pwd_clean = validate_password_strength(password)

    if repo.get_student(reg_clean):
        raise HTTPException(
            status_code=409,
            detail=f"Student with Registration Number {reg_clean} already exists.",
        )

    saved_count, has_embedding, training_message = await _validate_and_train_photos(
        reg_clean, photos
    )

    student_record = repo.upsert_student({
        "uid": f"student_{reg_clean}",
        "registrationNumber": reg_clean,
        "name": name_clean,
        "passwordHash": hash_password(pwd_clean),
        "branch": branch.strip() or "IoT & Automation",
        "semester": semester.strip() or "5th",
        "email": email.strip() or f"{reg_clean}@school.com",
        "role": "student",
        "hasEmbedding": has_embedding,
        "photoCount": saved_count,
        "isActive": True,
    })

    return {
        "success": True,
        "message": f"Student {reg_clean} added successfully! {training_message}",
        "student": sanitize_user_dict(student_record),
        "trained": has_embedding,
        "photoCount": saved_count,
    }


@router.post("/student/{reg_no}/photos")
async def upload_student_photos(
    reg_no: str,
    photos: List[UploadFile] = File(...),
):
    """Upload additional/replacement face photos and retrain embeddings for an existing student."""
    reg_clean = validate_registration_number(reg_no, role="student")
    existing = repo.get_student(reg_clean)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Student {reg_clean} not found.")

    saved_count, has_embedding, training_message = await _validate_and_train_photos(
        reg_clean, photos
    )
    updated = repo.update_student(
        reg_clean,
        {
            "hasEmbedding": has_embedding or existing.get("hasEmbedding", False),
            "photoCount": saved_count,
        },
    )

    return {
        "success": True,
        "message": training_message,
        "student": sanitize_user_dict(updated),
        "trained": has_embedding,
        "photoCount": saved_count,
    }


@router.put("/student/{reg_no}")
async def admin_update_student(reg_no: str, body: StudentUpdate):
    """Update student metadata or active status."""
    reg_clean = validate_registration_number(reg_no, role="student")
    updated = repo.update_student(reg_clean, body.model_dump(by_alias=True, exclude_none=True))
    if not updated:
        raise HTTPException(status_code=404, detail=f"Student {reg_clean} not found.")
    return {"success": True, "student": sanitize_user_dict(updated)}


@router.post("/add-professor")
async def add_professor(
    name: str = Form(...),
    registrationNumber: str = Form(...),
    password: str = Form(...),
    department: str = Form(default="IoT & Computer Science"),
    assignedClasses: int = Form(default=20),
):
    """Register a new professor / faculty member with bcrypt-hashed password."""
    reg_clean = validate_registration_number(registrationNumber, role="teacher")
    name_clean = name.strip()
    if not name_clean:
        raise HTTPException(status_code=400, detail="Professor name cannot be empty.")

    pwd_clean = validate_password_strength(password)

    if repo.get_professor(reg_clean):
        raise HTTPException(
            status_code=409,
            detail=f"Professor with ID {reg_clean} already exists.",
        )

    prof_record = repo.upsert_professor({
        "uid": reg_clean,
        "registrationNumber": reg_clean,
        "name": name_clean,
        "passwordHash": hash_password(pwd_clean),
        "department": department.strip() or "IoT & Computer Science",
        "email": f"{reg_clean}@faculty.school.com",
        "role": "teacher",
        "assignedClasses": max(0, int(assignedClasses)),
        "completedClasses": 0,
        "isActive": True,
    })

    return {
        "success": True,
        "message": f"Professor {name_clean} (ID: {reg_clean}) added successfully!",
        "professor": sanitize_user_dict(prof_record),
    }


@router.put("/professor/{reg_no}")
async def admin_update_professor(reg_no: str, body: ProfessorUpdate):
    """Update professor metadata or assigned class count."""
    reg_clean = validate_registration_number(reg_no, role="teacher")
    existing = repo.get_professor(reg_clean)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Professor {reg_clean} not found.")
    updates = body.model_dump(by_alias=True, exclude_none=True)
    updated = repo.upsert_professor({**existing, **updates, "registrationNumber": reg_clean})
    return {"success": True, "professor": sanitize_user_dict(updated)}


@router.delete("/student/{reg_no}")
async def delete_student(reg_no: str):
    """Delete a student and purge their face dataset & embedding."""
    reg_clean = validate_registration_number(reg_no, role="student")
    deleted = repo.delete_student(reg_clean)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Student {reg_clean} not found.")

    student_dir = safe_resolve_under(Path(settings.DATASET_DIR), reg_clean)
    if student_dir.exists():
        shutil.rmtree(student_dir, ignore_errors=True)

    emb_file = safe_resolve_under(Path(settings.EMBEDDINGS_DIR), f"{reg_clean}.npy")
    if emb_file.exists():
        emb_file.unlink(missing_ok=True)

    if attendance_service.recognizer:
        attendance_service.recognizer.remove_embedding(reg_clean)

    return {"success": True, "message": f"Student {reg_clean} deleted successfully."}


@router.delete("/professor/{reg_no}")
async def delete_professor(reg_no: str):
    """Delete a professor."""
    reg_clean = validate_registration_number(reg_no, role="teacher")
    deleted = repo.delete_professor(reg_clean)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Professor {reg_clean} not found.")
    return {"success": True, "message": f"Professor {reg_clean} deleted successfully."}
