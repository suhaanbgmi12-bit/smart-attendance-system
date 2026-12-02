"""
Local Thread-Safe Atomic JSON Store
===================================
Provides persistent local storage for development, offline mode, and unit tests.
Uses:
- RLock for thread-safe in-memory mutations
- Atomic temp-file + os.replace writes to prevent JSON corruption
- bcrypt password hashing with automatic migration of legacy plaintext passwords
- Deterministic attendance record keys (att_{sessionId}_{studentId}) to prevent duplicates
"""

import json
import logging
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from backend.config import settings
from backend.utils.security import (
    hash_password,
    is_bcrypt_hash,
    sanitize_user_dict,
    verify_password,
)

logger = logging.getLogger(__name__)


class LocalStore:
    """Thread-safe JSON store for local development and testing."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path or settings.LOCAL_DB_PATH)
        self._lock = threading.RLock()
        self.data: Dict = {
            "admins": {},
            "professors": {},
            "students": {},
            "subjects": {},
            "sessions": [],
            "attendance": [],
            "embeddings": {},
            "users": {},
        }
        self._load()

    def reset_path(self, db_path: Path, seed: bool = True) -> None:
        """Rebind store to a new JSON path (useful for isolated tests)."""
        with self._lock:
            self.db_path = Path(db_path)
            self.data = {
                "admins": {},
                "professors": {},
                "students": {},
                "subjects": {},
                "sessions": [],
                "attendance": [],
                "embeddings": {},
                "users": {},
            }
            if self.db_path.exists():
                self._load()
            elif seed:
                self._seed_default_data()

    def _hash_if_plain(self, record: Dict) -> bool:
        """Migrate legacy plaintext 'password' to bcrypt 'passwordHash'. Returns True if changed."""
        changed = False
        pwd_hash = record.get("passwordHash")
        plain = record.pop("password", None)
        if plain is not None:
            changed = True
            if not pwd_hash:
                record["passwordHash"] = plain if is_bcrypt_hash(plain) else hash_password(str(plain))
        elif pwd_hash and not is_bcrypt_hash(pwd_hash):
            record["passwordHash"] = hash_password(str(pwd_hash))
            changed = True
        return changed

    def _seed_default_data(self) -> None:
        """Seed initial admin, faculty, student, and subject records with bcrypt-hashed passwords."""
        with self._lock:
            self.data["admins"] = {
                "admin": {
                    "uid": "admin",
                    "registrationNumber": "admin",
                    "name": "System Administrator",
                    "email": "admin@school.com",
                    "passwordHash": hash_password("admin"),
                    "role": "admin",
                    "isActive": True,
                }
            }

            self.data["professors"] = {
                "12345": {
                    "uid": "12345",
                    "registrationNumber": "12345",
                    "name": "Ritesh Pawar",
                    "department": "Engineering",
                    "email": "12345@faculty.school.com",
                    "passwordHash": hash_password("Ritesh@1234"),
                    "role": "teacher",
                    "assignedClasses": 20,
                    "completedClasses": 0,
                    "isActive": True,
                }
            }

            self.data["students"] = {
                "12407347": {
                    "uid": "student_12407347",
                    "registrationNumber": "12407347",
                    "name": "Aman Chaurasiya",
                    "email": "12407347@school.com",
                    "branch": "Engineering",
                    "semester": "5th",
                    "passwordHash": hash_password("Aman@1234"),
                    "role": "student",
                    "hasEmbedding": True,
                    "isActive": True,
                },
                "12401883": {
                    "uid": "student_12401883",
                    "registrationNumber": "12401883",
                    "name": "Chandni Singh",
                    "email": "12401883@school.com",
                    "branch": "Engineering",
                    "semester": "5th",
                    "passwordHash": hash_password("Chandni@1234"),
                    "role": "student",
                    "hasEmbedding": True,
                    "isActive": True,
                },
                "12406752": {
                    "uid": "student_12406752",
                    "registrationNumber": "12406752",
                    "name": "Suhaan Mittal",
                    "email": "12406752@school.com",
                    "branch": "Engineering",
                    "semester": "5th",
                    "passwordHash": hash_password("Suhaan@1234"),
                    "role": "student",
                    "hasEmbedding": True,
                    "isActive": True,
                },
            }

            self.data["subjects"] = {
                "IOT301": {
                    "subjectId": "IOT301",
                    "subjectName": "Internet of Things & Embedded Systems",
                    "teacherId": "12345",
                    "code": "IOT301",
                }
            }

            self.data["sessions"] = []
            self.data["attendance"] = []
            self.data["embeddings"] = {}
            self._rebuild_users_index()
            self._save()
            logger.info("LocalStore seeded with bcrypt-hashed defaults.")

    def _rebuild_users_index(self) -> None:
        self.data["users"] = {
            **self.data.get("admins", {}),
            **self.data.get("professors", {}),
            **self.data.get("students", {}),
        }

    def _load(self) -> None:
        with self._lock:
            if self.db_path.exists():
                try:
                    with open(self.db_path, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                    if isinstance(loaded, dict):
                        self.data = loaded

                    for key in ["admins", "professors", "students", "subjects", "embeddings", "users"]:
                        if not isinstance(self.data.get(key), dict):
                            self.data[key] = {}
                    for key in ["sessions", "attendance"]:
                        if not isinstance(self.data.get(key), list):
                            self.data[key] = []

                    dirty = False
                    if "admin" not in self.data["admins"] and settings.AUTO_SEED_DEFAULTS:
                        self.data["admins"]["admin"] = {
                            "uid": "admin",
                            "registrationNumber": "admin",
                            "name": "System Administrator",
                            "email": "admin@school.com",
                            "passwordHash": hash_password("admin"),
                            "role": "admin",
                            "isActive": True,
                        }
                        dirty = True

                    for group in ("admins", "professors", "students"):
                        for rec in self.data[group].values():
                            if self._hash_if_plain(rec):
                                dirty = True

                    if not self.data["subjects"] and settings.AUTO_SEED_DEFAULTS:
                        self.data["subjects"]["IOT301"] = {
                            "subjectId": "IOT301",
                            "subjectName": "Internet of Things & Embedded Systems",
                            "teacherId": "12345",
                            "code": "IOT301",
                        }
                        dirty = True

                    if dirty:
                        self._rebuild_users_index()
                        self._save()
                except Exception as exc:
                    logger.error(f"Failed loading {self.db_path}: {exc}")
                    if settings.AUTO_SEED_DEFAULTS:
                        self._seed_default_data()
            elif settings.AUTO_SEED_DEFAULTS:
                self._seed_default_data()

    def _save(self) -> None:
        """Atomically persist data to disk."""
        with self._lock:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(
                dir=str(self.db_path.parent),
                prefix=".tmp_db_",
                suffix=".json",
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, indent=2, default=str)
                os.replace(tmp_path, self.db_path)
            except Exception:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
                raise

    # ── Authentication ───────────────────────────────────────
    def get_user_for_auth(self, user_id: str) -> Optional[Dict]:
        uid = user_id.strip()
        with self._lock:
            if uid.lower() == "admin":
                rec = self.data.get("admins", {}).get("admin")
                return dict(rec) if rec else None
            if uid in self.data.get("professors", {}):
                return dict(self.data["professors"][uid])
            if uid in self.data.get("students", {}):
                return dict(self.data["students"][uid])
            # Also allow lookup by uid (e.g. student_12401883)
            for group in ("admins", "professors", "students"):
                for rec in self.data.get(group, {}).values():
                    if rec.get("uid") == uid:
                        return dict(rec)
        return None

    def verify_credentials(self, user_id: str, password: str) -> Optional[Dict]:
        """Verify credentials strictly using bcrypt password hashes."""
        record = self.get_user_for_auth(user_id)
        if not record or record.get("isActive", True) is False:
            return None
        pwd_hash = record.get("passwordHash", "")
        if not verify_password(password.strip(), pwd_hash):
            return None
        return sanitize_user_dict(record)

    def update_user_password(self, uid: str, new_password_hash: str) -> bool:
        with self._lock:
            for group in ("admins", "professors", "students"):
                for key, rec in self.data.get(group, {}).items():
                    if rec.get("uid") == uid or key == uid:
                        rec["passwordHash"] = new_password_hash
                        rec.pop("password", None)
                        self._rebuild_users_index()
                        self._save()
                        return True
        return False

    # ── Students ─────────────────────────────────────────────
    def get_all_students(self) -> List[Dict]:
        with self._lock:
            return [sanitize_user_dict(s) for s in self.data.get("students", {}).values()]

    def get_student(self, reg_no: str) -> Optional[Dict]:
        with self._lock:
            s = self.data.get("students", {}).get(reg_no.strip())
            return sanitize_user_dict(s)

    def upsert_student(self, student: Dict) -> Dict:
        with self._lock:
            reg = str(student["registrationNumber"]).strip()
            record = dict(student)
            record["registrationNumber"] = reg
            record["role"] = "student"
            record["uid"] = record.get("uid") or f"student_{reg}"
            record.setdefault("isActive", True)
            self._hash_if_plain(record)
            self.data.setdefault("students", {})[reg] = record
            self._rebuild_users_index()
            self._save()
            return sanitize_user_dict(record)

    def delete_student(self, reg_no: str) -> bool:
        reg = reg_no.strip()
        with self._lock:
            if reg in self.data.get("students", {}):
                del self.data["students"][reg]
                self.data.get("embeddings", {}).pop(reg, None)
                self._rebuild_users_index()
                self._save()
                return True
        return False

    # ── Professors ───────────────────────────────────────────
    def get_all_professors(self) -> List[Dict]:
        with self._lock:
            return [sanitize_user_dict(p) for p in self.data.get("professors", {}).values()]

    def get_professor(self, reg_no: str) -> Optional[Dict]:
        with self._lock:
            p = self.data.get("professors", {}).get(reg_no.strip())
            return sanitize_user_dict(p)

    def upsert_professor(self, prof: Dict) -> Dict:
        with self._lock:
            reg = str(prof["registrationNumber"]).strip()
            record = dict(prof)
            record["registrationNumber"] = reg
            record["role"] = "teacher"
            record["uid"] = reg
            record["assignedClasses"] = int(record.get("assignedClasses", 20))
            record["completedClasses"] = int(record.get("completedClasses", 0))
            record.setdefault("isActive", True)
            self._hash_if_plain(record)
            self.data.setdefault("professors", {})[reg] = record
            self._rebuild_users_index()
            self._save()
            return sanitize_user_dict(record)

    def delete_professor(self, reg_no: str) -> bool:
        reg = reg_no.strip()
        with self._lock:
            if reg in self.data.get("professors", {}):
                del self.data["professors"][reg]
                self._rebuild_users_index()
                self._save()
                return True
        return False

    def increment_completed_classes(self, teacher_id: str) -> int:
        reg = teacher_id.strip()
        with self._lock:
            prof = self.data.get("professors", {}).get(reg)
            if prof:
                prof["completedClasses"] = int(prof.get("completedClasses", 0)) + 1
                self._rebuild_users_index()
                self._save()
                return prof["completedClasses"]
        return 0

    def get_professor_stats(self, teacher_id: str) -> Dict:
        reg = teacher_id.strip()
        with self._lock:
            prof = self.data.get("professors", {}).get(reg)
            finalized = [
                s for s in self.get_sessions(teacher_id=reg)
                if s.get("status") in {"completed", "stopped", "expired"}
            ]
            if not prof:
                return {
                    "assignedClasses": 20,
                    "completedClasses": len(finalized),
                    "remainingClasses": max(0, 20 - len(finalized)),
                    "name": f"Prof. {reg}",
                }
            assigned = int(prof.get("assignedClasses", 20))
            completed = max(int(prof.get("completedClasses", 0)), len(finalized))
            return {
                "assignedClasses": assigned,
                "completedClasses": completed,
                "remainingClasses": max(0, assigned - completed),
                "department": prof.get("department", "Engineering"),
                "name": prof.get("name", f"Prof. {reg}"),
            }

    # ── Subjects ─────────────────────────────────────────────
    def get_all_subjects(self, teacher_id: Optional[str] = None) -> List[Dict]:
        with self._lock:
            subjects = [dict(s) for s in self.data.get("subjects", {}).values()]
            if teacher_id:
                subjects = [s for s in subjects if s.get("teacherId") == teacher_id]
            return subjects

    def get_subject(self, subject_id: str) -> Optional[Dict]:
        with self._lock:
            s = self.data.get("subjects", {}).get(subject_id.strip())
            return dict(s) if s else None

    def upsert_subject(self, subject: Dict) -> Dict:
        with self._lock:
            sid = str(subject["subjectId"]).strip()
            record = {
                "subjectId": sid,
                "subjectName": str(subject.get("subjectName", "")).strip(),
                "teacherId": str(subject.get("teacherId", "")).strip(),
                "code": str(subject.get("code") or sid).strip(),
                "topic": str(subject.get("topic") or "").strip(),
                "classDate": subject.get("classDate"),
                "startTime": subject.get("startTime"),
                "endTime": subject.get("endTime"),
                "durationMinutes": subject.get("durationMinutes"),
                "createdAt": subject.get("createdAt"),
            }
            self.data.setdefault("subjects", {})[sid] = record
            self._save()
            return dict(record)

    def delete_subject(self, subject_id: str) -> bool:
        sid = subject_id.strip()
        with self._lock:
            if sid in self.data.get("subjects", {}):
                del self.data["subjects"][sid]
                self._save()
                return True
        return False

    # ── Sessions ─────────────────────────────────────────────
    def expire_stale_sessions(self) -> int:
        now = datetime.now(timezone.utc)
        expired_count = 0
        with self._lock:
            for s in self.data.get("sessions", []):
                if s.get("status") == "active":
                    exp_raw = s.get("expiresAt") or s.get("endTime")
                    if exp_raw:
                        try:
                            exp_dt = datetime.fromisoformat(exp_raw)
                            if exp_dt.tzinfo is None:
                                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                            if now >= exp_dt:
                                s["status"] = "expired"
                                s["endTime"] = exp_dt.isoformat()
                                expired_count += 1
                        except ValueError:
                            pass
            if expired_count:
                self._save()
        return expired_count

    def add_session(self, session: Dict) -> Dict:
        with self._lock:
            record = dict(session)
            self.data.setdefault("sessions", []).insert(0, record)
            self._save()
            return dict(record)

    def get_session(self, session_id: str) -> Optional[Dict]:
        self.expire_stale_sessions()
        with self._lock:
            for s in self.data.get("sessions", []):
                if s.get("sessionId") == session_id:
                    return dict(s)
        return None

    def update_session(self, session_id: str, updates: Dict) -> Optional[Dict]:
        with self._lock:
            for s in self.data.get("sessions", []):
                if s.get("sessionId") == session_id:
                    s.update(updates)
                    self._save()
                    return dict(s)
        return None

    def get_sessions(
        self,
        teacher_id: Optional[str] = None,
        subject_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[Dict]:
        self.expire_stale_sessions()
        with self._lock:
            sessions = [dict(s) for s in self.data.get("sessions", [])]
            if teacher_id:
                sessions = [s for s in sessions if s.get("teacherId") == teacher_id]
            if subject_id:
                sessions = [s for s in sessions if s.get("subjectId") == subject_id]
            if status:
                sessions = [s for s in sessions if s.get("status") == status]
            sessions.sort(key=lambda s: s.get("startTime", ""), reverse=True)
            return sessions

    # ── Attendance Records (Idempotent) ──────────────────────
    def upsert_attendance_record(self, record: Dict) -> Tuple[Dict, bool]:
        """
        Idempotently insert or update an attendance record by deterministic ID att_{sessionId}_{studentId}.
        Returns (saved_record, is_new).
        """
        with self._lock:
            session_id = str(record.get("sessionId", "")).strip()
            student_id = str(record.get("studentId", "")).strip()
            rec_id = f"att_{session_id}_{student_id}" if session_id else record.get("id") or f"att_{student_id}_{int(datetime.now(timezone.utc).timestamp())}"

            records = self.data.setdefault("attendance", [])
            for idx, existing in enumerate(records):
                if (
                    existing.get("id") == rec_id
                    or (
                        session_id
                        and existing.get("sessionId") == session_id
                        and existing.get("studentId") == student_id
                    )
                ):
                    updated = {**existing, **record, "id": rec_id}
                    records[idx] = updated
                    self._save()
                    return dict(updated), False

            new_rec = {**record, "id": rec_id}
            records.insert(0, new_rec)
            self._save()
            return dict(new_rec), True

    def get_attendance(
        self,
        subject_id: Optional[str] = None,
        student_id: Optional[str] = None,
        date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> List[Dict]:
        with self._lock:
            records = [dict(r) for r in self.data.get("attendance", [])]
            if subject_id:
                records = [r for r in records if r.get("subjectId") == subject_id]
            if student_id:
                records = [r for r in records if r.get("studentId") == student_id]
            if date:
                records = [r for r in records if r.get("date") == date]
            if session_id:
                records = [r for r in records if r.get("sessionId") == session_id]
            records.sort(key=lambda r: f"{r.get('date', '')} {r.get('time', '')}", reverse=True)
            return records

    # ── Embeddings ───────────────────────────────────────────
    def save_embedding(self, reg_no: str, vector: List[float]) -> None:
        with self._lock:
            self.data.setdefault("embeddings", {})[reg_no.strip()] = {
                "registrationNumber": reg_no.strip(),
                "vector": vector,
                "updatedAt": datetime.now(timezone.utc).isoformat(),
            }
            if reg_no.strip() in self.data.get("students", {}):
                self.data["students"][reg_no.strip()]["hasEmbedding"] = True
            self._save()

    def get_all_embeddings(self) -> Dict[str, List[float]]:
        with self._lock:
            return {
                k: v["vector"]
                for k, v in self.data.get("embeddings", {}).items()
                if isinstance(v, dict) and isinstance(v.get("vector"), list)
            }

    def delete_embedding(self, reg_no: str) -> None:
        with self._lock:
            self.data.get("embeddings", {}).pop(reg_no.strip(), None)
            if reg_no.strip() in self.data.get("students", {}):
                self.data["students"][reg_no.strip()]["hasEmbedding"] = False
            self._save()


local_store = LocalStore()
