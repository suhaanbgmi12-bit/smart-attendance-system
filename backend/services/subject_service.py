"""
Subject Service
================
CRUD operations for subjects backed by the unified DataRepository.
"""

import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from backend.services.repository import repo
from backend.utils.security import validate_subject_id

logger = logging.getLogger(__name__)


def _generate_subject_id(subject_name: str) -> str:
    """Build a unique Subject/Class ID (2-24 safe chars) from the subject name."""
    words = [re.sub(r"[^A-Za-z0-9]", "", w) for w in subject_name.split()]
    words = [w for w in words if w]
    if len(words) >= 2:
        prefix = "".join(w[0] for w in words[:4]).upper()
    elif words:
        prefix = words[0][:6].upper()
    else:
        prefix = "CLS"
    if len(prefix) < 2:
        prefix = (prefix + "CLS")[:3]

    for _ in range(10):
        candidate = f"{prefix}_{uuid.uuid4().hex[:5].upper()}"[:24]
        if not repo.get_subject(candidate):
            return candidate
    return f"CLS_{uuid.uuid4().hex[:8].upper()}"


def _validate_schedule(
    class_date: Optional[str],
    start_time: Optional[str],
    end_time: Optional[str],
) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[int]]:
    """Validate optional class schedule date/times and compute class duration in minutes."""
    clean_date = class_date.strip() if isinstance(class_date, str) and class_date.strip() else None
    clean_start = start_time.strip() if isinstance(start_time, str) and start_time.strip() else None
    clean_end = end_time.strip() if isinstance(end_time, str) and end_time.strip() else None

    if clean_date:
        try:
            datetime.strptime(clean_date, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Invalid classDate format. Expected YYYY-MM-DD.")

    start_dt = None
    end_dt = None
    if clean_start:
        try:
            start_dt = datetime.strptime(clean_start, "%H:%M")
        except ValueError:
            raise ValueError("Invalid startTime format. Expected HH:MM (24-hour).")
    if clean_end:
        try:
            end_dt = datetime.strptime(clean_end, "%H:%M")
        except ValueError:
            raise ValueError("Invalid endTime format. Expected HH:MM (24-hour).")

    duration_minutes: Optional[int] = None
    if start_dt and end_dt:
        diff_minutes = int((end_dt - start_dt).total_seconds() // 60)
        if diff_minutes <= 0:
            raise ValueError("End time must be after start time.")
        duration_minutes = diff_minutes
    elif start_dt or end_dt:
        raise ValueError("Both startTime and endTime are required when specifying class time.")

    return clean_date, clean_start, clean_end, duration_minutes


class SubjectService:
    """Handles subject and class schedule operations across Firestore and LocalStore."""

    @staticmethod
    def get_all(teacher_id: Optional[str] = None) -> List[Dict]:
        return repo.get_all_subjects(teacher_id=teacher_id)

    @staticmethod
    def get_by_id(subject_id: str) -> Optional[Dict]:
        sid = validate_subject_id(subject_id)
        return repo.get_subject(sid)

    @staticmethod
    def create(subject_data: Dict) -> Dict:
        subject_name = str(subject_data.get("subjectName", "")).strip()
        if len(subject_name) < 2:
            raise ValueError("subjectName must be at least 2 characters.")

        raw_sid = (subject_data.get("subjectId") or "").strip()
        if raw_sid:
            sid = validate_subject_id(raw_sid)
            if repo.get_subject(sid):
                raise ValueError(f"Subject {sid} already exists")
        else:
            sid = _generate_subject_id(subject_name)

        teacher_id = str(subject_data.get("teacherId") or "").strip()
        if not teacher_id:
            raise ValueError("teacherId is required")

        if not repo.get_professor(teacher_id):
            raise ValueError(f"Professor with ID '{teacher_id}' does not exist")

        topic = str(subject_data.get("topic") or "").strip()
        class_date, start_time, end_time, duration_minutes = _validate_schedule(
            subject_data.get("classDate"),
            subject_data.get("startTime"),
            subject_data.get("endTime"),
        )

        return repo.upsert_subject({
            "subjectId": sid,
            "subjectName": subject_name,
            "teacherId": teacher_id,
            "code": sid,
            "topic": topic,
            "classDate": class_date,
            "startTime": start_time,
            "endTime": end_time,
            "durationMinutes": duration_minutes,
            "createdAt": datetime.now(timezone.utc).isoformat(),
        })

    @staticmethod
    def update(subject_id: str, update_data: Dict) -> Dict:
        sid = validate_subject_id(subject_id)
        existing = repo.get_subject(sid)
        if not existing:
            raise ValueError(f"Subject {sid} not found")

        teacher_id = update_data.get("teacherId")
        if teacher_id is not None:
            teacher_id = str(teacher_id).strip()
            if not repo.get_professor(teacher_id):
                raise ValueError(f"Professor with ID '{teacher_id}' does not exist")

        class_date = update_data.get("classDate", existing.get("classDate"))
        start_time = update_data.get("startTime", existing.get("startTime"))
        end_time = update_data.get("endTime", existing.get("endTime"))
        clean_date, clean_start, clean_end, duration_minutes = _validate_schedule(
            class_date, start_time, end_time
        )

        merged = {
            "subjectId": sid,
            "subjectName": (update_data.get("subjectName") or existing["subjectName"]).strip(),
            "teacherId": teacher_id if teacher_id is not None else existing["teacherId"],
            "code": sid,
            "topic": update_data["topic"].strip() if update_data.get("topic") is not None else existing.get("topic", ""),
            "classDate": clean_date,
            "startTime": clean_start,
            "endTime": clean_end,
            "durationMinutes": duration_minutes if duration_minutes is not None else existing.get("durationMinutes"),
            "createdAt": existing.get("createdAt"),
        }
        return repo.upsert_subject(merged)

    @staticmethod
    def delete(subject_id: str) -> bool:
        sid = validate_subject_id(subject_id)
        if not repo.delete_subject(sid):
            raise ValueError(f"Subject {sid} not found")
        return True
