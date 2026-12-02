"""
Unified Data Repository
=======================
Single source of truth for all database operations across:
- Cloud mode (Firebase Firestore — recommended for AWS Lambda / production)
- Local mode (Thread-safe atomic LocalStore — for local dev & isolated tests)

Standardizes collection names:
- admins
- professors
- students
- users
- subjects
- attendance_sessions
- attendance_records (deterministic doc ID: att_{sessionId}_{studentId})
- face_embeddings
"""

import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from google.cloud import firestore as gc_firestore

from backend.config import settings
from backend.firebase.firebase_init import get_firestore, is_firebase_initialized
from backend.services.local_store import local_store
from backend.utils.security import hash_password, sanitize_user_dict, verify_password

logger = logging.getLogger(__name__)


class DataRepository:
    """Unified repository routing all reads/writes to one authoritative backend."""

    COL_ADMINS = "admins"
    COL_PROFESSORS = "professors"
    COL_STUDENTS = "students"
    COL_USERS = "users"
    COL_SUBJECTS = "subjects"
    COL_SESSIONS = "attendance_sessions"
    COL_ATTENDANCE = "attendance_records"
    COL_EMBEDDINGS = "face_embeddings"

    def use_firestore(self) -> bool:
        mode = (settings.STORAGE_BACKEND or "auto").lower()
        if mode == "local":
            return False
        if mode == "firestore":
            if not is_firebase_initialized():
                raise RuntimeError("STORAGE_BACKEND=firestore requires initialized Firebase credentials.")
            return True
        # auto mode
        if is_firebase_initialized():
            return True
        if settings.is_production:
            raise RuntimeError(
                "Production environment requires Firestore. Configure FIREBASE_CREDENTIALS_JSON "
                "or FIREBASE_CREDENTIALS_PATH (or explicitly set STORAGE_BACKEND=local for testing)."
            )
        return False

    def ensure_defaults(self) -> None:
        """Seed minimal admin & default subject into Firestore only if missing and AUTO_SEED_DEFAULTS is enabled."""
        if not settings.AUTO_SEED_DEFAULTS or not self.use_firestore():
            return
        try:
            db = get_firestore()
            admin_ref = db.collection(self.COL_ADMINS).document("admin")
            if not admin_ref.get().exists:
                admin_doc = {
                    "uid": "admin",
                    "registrationNumber": "admin",
                    "name": "System Administrator",
                    "email": "admin@school.com",
                    "passwordHash": hash_password("admin"),
                    "role": "admin",
                    "isActive": True,
                }
                admin_ref.set(admin_doc)
                db.collection(self.COL_USERS).document("admin").set(admin_doc, merge=True)
                logger.info("Seeded default admin document in Firestore")
        except Exception as exc:
            logger.warning(f"Could not ensure Firestore defaults: {exc}")

    # ── Authentication & User Lookup ─────────────────────────

    def get_user_for_auth(self, user_id: str) -> Optional[Dict]:
        uid = user_id.strip()
        if not self.use_firestore():
            return local_store.get_user_for_auth(uid)

        db = get_firestore()
        if uid.lower() == "admin":
            doc = db.collection(self.COL_ADMINS).document("admin").get()
            if doc.exists:
                return doc.to_dict()

        for col_name, doc_id in (
            (self.COL_PROFESSORS, uid),
            (self.COL_STUDENTS, uid),
            (self.COL_USERS, uid),
            (self.COL_USERS, f"student_{uid}"),
        ):
            doc = db.collection(col_name).document(doc_id).get()
            if doc.exists:
                data = doc.to_dict()
                data.setdefault("uid", doc.id)
                return data
        return None

    def get_user_by_uid(self, uid: str, role_hint: Optional[str] = None) -> Optional[Dict]:
        cleaned = uid.strip()
        if not self.use_firestore():
            rec = local_store.get_user_for_auth(cleaned)
            return sanitize_user_dict(rec)

        db = get_firestore()
        if role_hint == "admin" or cleaned == "admin":
            doc = db.collection(self.COL_ADMINS).document("admin").get()
            if doc.exists:
                return sanitize_user_dict(doc.to_dict())

        if role_hint == "teacher":
            doc = db.collection(self.COL_PROFESSORS).document(cleaned).get()
            if doc.exists:
                data = doc.to_dict()
                data.setdefault("uid", doc.id)
                data.setdefault("role", "teacher")
                return sanitize_user_dict(data)

        if role_hint == "student":
            reg = cleaned.removeprefix("student_")
            doc = db.collection(self.COL_STUDENTS).document(reg).get()
            if doc.exists:
                data = doc.to_dict()
                data.setdefault("uid", f"student_{doc.id}")
                data.setdefault("registrationNumber", doc.id)
                data.setdefault("role", "student")
                return sanitize_user_dict(data)

        doc = db.collection(self.COL_USERS).document(cleaned).get()
        if doc.exists:
            data = doc.to_dict()
            data.setdefault("uid", doc.id)
            return sanitize_user_dict(data)
        return None

    def verify_credentials(self, user_id: str, password: str) -> Optional[Dict]:
        if not self.use_firestore():
            return local_store.verify_credentials(user_id, password)

        record = self.get_user_for_auth(user_id)
        if not record or record.get("isActive", True) is False:
            return None
        pwd_hash = record.get("passwordHash", "")
        if not verify_password(password.strip(), pwd_hash):
            return None
        return sanitize_user_dict(record)

    def update_user_password(self, uid: str, reg_no: Optional[str], role: str, new_password_hash: str) -> bool:
        if not self.use_firestore():
            return local_store.update_user_password(uid, new_password_hash)

        db = get_firestore()
        if role == "admin":
            db.collection(self.COL_ADMINS).document("admin").set({"passwordHash": new_password_hash}, merge=True)
            db.collection(self.COL_USERS).document("admin").set({"passwordHash": new_password_hash}, merge=True)
            return True
        if role == "teacher":
            target_id = reg_no or uid
            db.collection(self.COL_PROFESSORS).document(target_id).set({"passwordHash": new_password_hash}, merge=True)
            db.collection(self.COL_USERS).document(target_id).set({"passwordHash": new_password_hash}, merge=True)
            return True
        target_reg = reg_no or uid.removeprefix("student_")
        db.collection(self.COL_STUDENTS).document(target_reg).set({"passwordHash": new_password_hash}, merge=True)
        db.collection(self.COL_USERS).document(f"student_{target_reg}").set({"passwordHash": new_password_hash}, merge=True)
        return True

    # ── Students ─────────────────────────────────────────────

    def get_all_students(self) -> List[Dict]:
        if not self.use_firestore():
            return local_store.get_all_students()

        db = get_firestore()
        docs = db.collection(self.COL_STUDENTS).stream()
        students = []
        for doc in docs:
            data = doc.to_dict()
            data["registrationNumber"] = doc.id
            data.setdefault("uid", f"student_{doc.id}")
            data.setdefault("role", "student")
            students.append(sanitize_user_dict(data))
        return students

    def get_student(self, reg_no: str) -> Optional[Dict]:
        cleaned = reg_no.strip()
        if not self.use_firestore():
            return local_store.get_student(cleaned)

        db = get_firestore()
        doc = db.collection(self.COL_STUDENTS).document(cleaned).get()
        if not doc.exists:
            return None
        data = doc.to_dict()
        data["registrationNumber"] = doc.id
        data.setdefault("uid", f"student_{doc.id}")
        data.setdefault("role", "student")
        return sanitize_user_dict(data)

    def upsert_student(self, student_data: Dict) -> Dict:
        if not self.use_firestore():
            return local_store.upsert_student(student_data)

        db = get_firestore()
        reg = str(student_data["registrationNumber"]).strip()
        record = dict(student_data)
        record["registrationNumber"] = reg
        record["uid"] = record.get("uid") or f"student_{reg}"
        record["role"] = "student"
        record.setdefault("isActive", True)
        if "password" in record:
            plain = record.pop("password")
            if plain and "passwordHash" not in record:
                record["passwordHash"] = hash_password(str(plain))

        db.collection(self.COL_STUDENTS).document(reg).set(record, merge=True)
        db.collection(self.COL_USERS).document(record["uid"]).set(record, merge=True)
        return sanitize_user_dict(record)

    def update_student(self, reg_no: str, updates: Dict) -> Optional[Dict]:
        cleaned = reg_no.strip()
        if not self.use_firestore():
            existing = local_store.get_student(cleaned)
            if not existing:
                return None
            return local_store.upsert_student({**existing, **updates, "registrationNumber": cleaned})

        db = get_firestore()
        ref = db.collection(self.COL_STUDENTS).document(cleaned)
        if not ref.get().exists:
            return None
        clean_updates = {k: v for k, v in updates.items() if v is not None and k != "password"}
        if clean_updates:
            ref.update(clean_updates)
            db.collection(self.COL_USERS).document(f"student_{cleaned}").set(clean_updates, merge=True)
        return self.get_student(cleaned)

    def delete_student(self, reg_no: str) -> bool:
        cleaned = reg_no.strip()
        if not self.use_firestore():
            return local_store.delete_student(cleaned)

        db = get_firestore()
        ref = db.collection(self.COL_STUDENTS).document(cleaned)
        if not ref.get().exists:
            return False
        ref.delete()
        db.collection(self.COL_USERS).document(f"student_{cleaned}").delete()
        db.collection(self.COL_EMBEDDINGS).document(cleaned).delete()
        return True

    # ── Professors ───────────────────────────────────────────

    def get_all_professors(self) -> List[Dict]:
        if not self.use_firestore():
            return local_store.get_all_professors()

        db = get_firestore()
        docs = db.collection(self.COL_PROFESSORS).stream()
        professors = []
        for doc in docs:
            data = doc.to_dict()
            data["registrationNumber"] = doc.id
            data.setdefault("uid", doc.id)
            data.setdefault("role", "teacher")
            professors.append(sanitize_user_dict(data))
        return professors

    def get_professor(self, reg_no: str) -> Optional[Dict]:
        cleaned = reg_no.strip()
        if not self.use_firestore():
            return local_store.get_professor(cleaned)

        db = get_firestore()
        doc = db.collection(self.COL_PROFESSORS).document(cleaned).get()
        if not doc.exists:
            return None
        data = doc.to_dict()
        data["registrationNumber"] = doc.id
        data.setdefault("uid", doc.id)
        data.setdefault("role", "teacher")
        return sanitize_user_dict(data)

    def upsert_professor(self, prof_data: Dict) -> Dict:
        if not self.use_firestore():
            return local_store.upsert_professor(prof_data)

        db = get_firestore()
        reg = str(prof_data["registrationNumber"]).strip()
        record = dict(prof_data)
        record["registrationNumber"] = reg
        record["uid"] = reg
        record["role"] = "teacher"
        record["assignedClasses"] = int(record.get("assignedClasses", 20))
        record["completedClasses"] = int(record.get("completedClasses", 0))
        record.setdefault("isActive", True)
        if "password" in record:
            plain = record.pop("password")
            if plain and "passwordHash" not in record:
                record["passwordHash"] = hash_password(str(plain))

        db.collection(self.COL_PROFESSORS).document(reg).set(record, merge=True)
        db.collection(self.COL_USERS).document(reg).set(record, merge=True)
        return sanitize_user_dict(record)

    def delete_professor(self, reg_no: str) -> bool:
        cleaned = reg_no.strip()
        if not self.use_firestore():
            return local_store.delete_professor(cleaned)

        db = get_firestore()
        ref = db.collection(self.COL_PROFESSORS).document(cleaned)
        if not ref.get().exists:
            return False
        ref.delete()
        db.collection(self.COL_USERS).document(cleaned).delete()
        return True

    def increment_completed_classes(self, teacher_id: str) -> int:
        if not self.use_firestore():
            return local_store.increment_completed_classes(teacher_id)

        db = get_firestore()
        ref = db.collection(self.COL_PROFESSORS).document(teacher_id.strip())
        ref.set({"completedClasses": gc_firestore.Increment(1)}, merge=True)
        updated = ref.get()
        return int(updated.to_dict().get("completedClasses", 0)) if updated.exists else 0

    def get_professor_stats(self, teacher_id: str) -> Dict:
        if not self.use_firestore():
            return local_store.get_professor_stats(teacher_id)

        reg = teacher_id.strip()
        prof = self.get_professor(reg)
        finalized = [
            s for s in self.get_sessions(teacher_id=reg)
            if s.get("status") in {"completed", "stopped", "expired"}
        ]
        assigned = int(prof.get("assignedClasses", 20)) if prof else 20
        completed = max(int(prof.get("completedClasses", 0)) if prof else 0, len(finalized))
        return {
            "assignedClasses": assigned,
            "completedClasses": completed,
            "remainingClasses": max(0, assigned - completed),
            "department": prof.get("department", "Engineering") if prof else "Engineering",
            "name": prof.get("name", f"Prof. {reg}") if prof else f"Prof. {reg}",
        }

    # ── Subjects ─────────────────────────────────────────────

    def get_all_subjects(self, teacher_id: Optional[str] = None) -> List[Dict]:
        if not self.use_firestore():
            return local_store.get_all_subjects(teacher_id)

        db = get_firestore()
        query = db.collection(self.COL_SUBJECTS)
        if teacher_id:
            query = query.where("teacherId", "==", teacher_id.strip())
        subjects = []
        for doc in query.stream():
            data = doc.to_dict()
            data["subjectId"] = doc.id
            data.setdefault("code", doc.id)
            subjects.append(data)
        return subjects

    def get_subject(self, subject_id: str) -> Optional[Dict]:
        if not self.use_firestore():
            return local_store.get_subject(subject_id)

        db = get_firestore()
        doc = db.collection(self.COL_SUBJECTS).document(subject_id.strip()).get()
        if not doc.exists:
            return None
        data = doc.to_dict()
        data["subjectId"] = doc.id
        data.setdefault("code", doc.id)
        return data

    def upsert_subject(self, subject_data: Dict) -> Dict:
        if not self.use_firestore():
            return local_store.upsert_subject(subject_data)

        db = get_firestore()
        sid = str(subject_data["subjectId"]).strip()
        record = {
            "subjectId": sid,
            "subjectName": str(subject_data.get("subjectName", "")).strip(),
            "teacherId": str(subject_data.get("teacherId", "")).strip(),
            "code": str(subject_data.get("code") or sid).strip(),
            "topic": str(subject_data.get("topic") or "").strip(),
            "classDate": subject_data.get("classDate"),
            "startTime": subject_data.get("startTime"),
            "endTime": subject_data.get("endTime"),
            "durationMinutes": subject_data.get("durationMinutes"),
            "createdAt": subject_data.get("createdAt"),
        }
        db.collection(self.COL_SUBJECTS).document(sid).set(record, merge=True)
        return record

    def delete_subject(self, subject_id: str) -> bool:
        if not self.use_firestore():
            return local_store.delete_subject(subject_id)

        db = get_firestore()
        ref = db.collection(self.COL_SUBJECTS).document(subject_id.strip())
        if not ref.get().exists:
            return False
        ref.delete()
        return True

    # ── Attendance Sessions (Multi-Session + Lazy Expiry) ────

    def _check_and_expire_firestore_session(self, db, doc_id: str, data: Dict) -> Dict:
        if data.get("status") == "active":
            exp_raw = data.get("expiresAt") or data.get("endTime")
            if exp_raw:
                try:
                    exp_dt = datetime.fromisoformat(exp_raw)
                    if exp_dt.tzinfo is None:
                        exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                    if datetime.now(timezone.utc) >= exp_dt:
                        updates = {"status": "expired", "endTime": exp_dt.isoformat()}
                        db.collection(self.COL_SESSIONS).document(doc_id).update(updates)
                        data = {**data, **updates}
                except ValueError:
                    pass
        return data

    def add_session(self, session_data: Dict) -> Dict:
        if not self.use_firestore():
            return local_store.add_session(session_data)

        db = get_firestore()
        sid = session_data["sessionId"]
        db.collection(self.COL_SESSIONS).document(sid).set(session_data)
        return dict(session_data)

    def get_session(self, session_id: str) -> Optional[Dict]:
        if not self.use_firestore():
            return local_store.get_session(session_id)

        db = get_firestore()
        doc = db.collection(self.COL_SESSIONS).document(session_id.strip()).get()
        if not doc.exists:
            return None
        data = doc.to_dict()
        data.setdefault("sessionId", doc.id)
        return self._check_and_expire_firestore_session(db, doc.id, data)

    def update_session(self, session_id: str, updates: Dict) -> Optional[Dict]:
        if not self.use_firestore():
            return local_store.update_session(session_id, updates)

        db = get_firestore()
        ref = db.collection(self.COL_SESSIONS).document(session_id.strip())
        if not ref.get().exists:
            return None
        ref.update(updates)
        return self.get_session(session_id)

    def get_sessions(
        self,
        teacher_id: Optional[str] = None,
        subject_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[Dict]:
        if not self.use_firestore():
            return local_store.get_sessions(
                teacher_id=teacher_id,
                subject_id=subject_id,
                status=status,
            )

        db = get_firestore()
        # Use single equality filter in Firestore to avoid requiring composite indexes
        query = db.collection(self.COL_SESSIONS)
        if teacher_id:
            query = query.where("teacherId", "==", teacher_id.strip())
        elif subject_id:
            query = query.where("subjectId", "==", subject_id.strip())
        elif status:
            query = query.where("status", "==", status.strip())

        sessions = []
        for doc in query.stream():
            data = doc.to_dict()
            data.setdefault("sessionId", doc.id)
            data = self._check_and_expire_firestore_session(db, doc.id, data)
            if teacher_id and data.get("teacherId") != teacher_id.strip():
                continue
            if subject_id and data.get("subjectId") != subject_id.strip():
                continue
            if status and data.get("status") != status.strip():
                continue
            sessions.append(data)

        sessions.sort(key=lambda s: s.get("startTime", ""), reverse=True)
        return sessions

    # ── Attendance Records (Idempotent) ──────────────────────

    def upsert_attendance_record(self, record: Dict) -> Tuple[Dict, bool]:
        if not self.use_firestore():
            return local_store.upsert_attendance_record(record)

        db = get_firestore()
        session_id = str(record.get("sessionId", "")).strip()
        student_id = str(record.get("studentId", "")).strip()
        rec_id = f"att_{session_id}_{student_id}" if session_id else record.get("id") or f"att_{student_id}_{int(datetime.now(timezone.utc).timestamp())}"
        ref = db.collection(self.COL_ATTENDANCE).document(rec_id)
        existing = ref.get().exists
        payload = {**record, "id": rec_id}
        ref.set(payload, merge=True)
        return payload, not existing

    def get_attendance(
        self,
        subject_id: Optional[str] = None,
        student_id: Optional[str] = None,
        date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> List[Dict]:
        if not self.use_firestore():
            return local_store.get_attendance(
                subject_id=subject_id,
                student_id=student_id,
                date=date,
                session_id=session_id,
            )

        db = get_firestore()
        # Apply most selective single equality filter in Firestore, rest in memory
        query = db.collection(self.COL_ATTENDANCE)
        if session_id:
            query = query.where("sessionId", "==", session_id.strip())
        elif student_id:
            query = query.where("studentId", "==", student_id.strip())
        elif subject_id:
            query = query.where("subjectId", "==", subject_id.strip())
        elif date:
            query = query.where("date", "==", date.strip())

        records = []
        for doc in query.stream():
            data = doc.to_dict()
            data["id"] = doc.id
            if subject_id and data.get("subjectId") != subject_id.strip():
                continue
            if student_id and data.get("studentId") != student_id.strip():
                continue
            if date and data.get("date") != date.strip():
                continue
            if session_id and data.get("sessionId") != session_id.strip():
                continue
            records.append(data)

        records.sort(key=lambda r: f"{r.get('date', '')} {r.get('time', '')}", reverse=True)
        return records

    # ── Embeddings (Cross-Instance Serverless Sync) ──────────

    def save_embedding(self, reg_no: str, vector: List[float]) -> None:
        if not self.use_firestore():
            local_store.save_embedding(reg_no, vector)
            return

        db = get_firestore()
        cleaned = reg_no.strip()
        db.collection(self.COL_EMBEDDINGS).document(cleaned).set({
            "registrationNumber": cleaned,
            "vector": vector,
            "updatedAt": datetime.now(timezone.utc).isoformat(),
        })
        db.collection(self.COL_STUDENTS).document(cleaned).set({"hasEmbedding": True}, merge=True)

    def get_all_embeddings(self) -> Dict[str, List[float]]:
        if not self.use_firestore():
            return local_store.get_all_embeddings()

        db = get_firestore()
        result: Dict[str, List[float]] = {}
        for doc in db.collection(self.COL_EMBEDDINGS).stream():
            data = doc.to_dict()
            vec = data.get("vector")
            if isinstance(vec, list) and vec:
                result[doc.id] = vec
        return result

    def delete_embedding(self, reg_no: str) -> None:
        if not self.use_firestore():
            local_store.delete_embedding(reg_no)
            return

        db = get_firestore()
        cleaned = reg_no.strip()
        db.collection(self.COL_EMBEDDINGS).document(cleaned).delete()
        ref = db.collection(self.COL_STUDENTS).document(cleaned)
        if ref.get().exists:
            ref.update({"hasEmbedding": False})


repo = DataRepository()

