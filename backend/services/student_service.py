"""
Student Service
================
CRUD operations for students backed by the unified DataRepository.
"""

import logging
from pathlib import Path
from typing import Dict, List, Optional

from backend.config import settings
from backend.services.repository import repo
from backend.utils.security import hash_password, validate_password_strength, validate_registration_number

logger = logging.getLogger(__name__)


class StudentService:
    """Handles student data operations uniformly across Firestore or LocalStore."""

    @staticmethod
    def get_all() -> List[Dict]:
        students = repo.get_all_students()
        embeddings_map = repo.get_all_embeddings()
        emb_dir = Path(settings.EMBEDDINGS_DIR)
        bundled_dir = Path(settings.BUNDLED_EMBEDDINGS_DIR)

        enriched = []
        for s in students:
            reg = s.get("registrationNumber", "")
            has_emb = bool(
                s.get("hasEmbedding")
                or reg in embeddings_map
                or (emb_dir / f"{reg}.npy").exists()
                or (bundled_dir / f"{reg}.npy").exists()
            )
            enriched.append({**s, "hasEmbedding": has_emb})
        return enriched

    @staticmethod
    def get_by_id(registration_number: str) -> Optional[Dict]:
        reg = validate_registration_number(registration_number, role="student")
        return repo.get_student(reg)

    @staticmethod
    def create(student_data: Dict) -> Dict:
        reg_number = validate_registration_number(
            student_data.get("registrationNumber", ""), role="student"
        )
        if repo.get_student(reg_number):
            raise ValueError(f"Student {reg_number} already exists")

        raw_pwd = student_data.get("password")
        pwd_hash = (
            hash_password(validate_password_strength(raw_pwd))
            if raw_pwd
            else hash_password(f"{reg_number}@1234")
        )

        payload = {
            "uid": f"student_{reg_number}",
            "registrationNumber": reg_number,
            "name": str(student_data.get("name", "")).strip(),
            "branch": str(student_data.get("branch", "IoT & Automation")).strip(),
            "semester": str(student_data.get("semester", "5th")).strip(),
            "email": str(student_data.get("email") or f"{reg_number}@school.com").strip(),
            "photoURL": str(student_data.get("photoURL", "")).strip(),
            "passwordHash": pwd_hash,
            "role": "student",
            "hasEmbedding": False,
            "isActive": True,
        }
        return repo.upsert_student(payload)

    @staticmethod
    def update(registration_number: str, update_data: Dict) -> Dict:
        reg = validate_registration_number(registration_number, role="student")
        updated = repo.update_student(reg, update_data)
        if not updated:
            raise ValueError(f"Student {reg} not found")
        return updated

    @staticmethod
    def delete(registration_number: str) -> bool:
        reg = validate_registration_number(registration_number, role="student")
        deleted = repo.delete_student(reg)
        if not deleted:
            raise ValueError(f"Student {reg} not found")
        return True

    @staticmethod
    def get_name_map() -> Dict[str, str]:
        students = repo.get_all_students()
        return {
            s["registrationNumber"]: s.get("name", s["registrationNumber"])
            for s in students
            if s.get("registrationNumber")
        }
