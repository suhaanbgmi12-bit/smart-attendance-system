"""
Attendance Service
===================
Stateless, serverless-compatible core business logic for the attendance system:
- Multi-session concurrency with overlapping-class prevention (per teacher & per subject)
- Lazy UTC timeout expiration (safe across AWS Lambda freezes/restarts)
- Lazy AI model initialization + shared embedding sync across Lambda containers
- Stateless HTTP frame recognition + WebSocket live streaming support
- Deterministic idempotent attendance persistence (zero duplicate records)
"""

import asyncio
import base64
import json
import logging
import threading
import uuid
from datetime import timedelta
from typing import Dict, List, Optional, Set, Tuple

import cv2
import numpy as np
from fastapi import HTTPException

from backend.config import settings
from backend.services.repository import repo
from backend.services.student_service import StudentService
from backend.utils.helpers import parse_iso_datetime, utc_now, utc_now_iso
from backend.utils.security import validate_registration_number, validate_subject_id
from recognition.face_engine import FaceEngine
from recognition.recognizer import FaceRecognizer

if settings.CAMERA_MODE == "server" and not settings.IS_LAMBDA:
    from recognition.camera import CameraSource
else:
    CameraSource = None

logger = logging.getLogger(__name__)

MAX_FRAME_BYTES = 5 * 1024 * 1024  # 5 MB safety limit


def _enrich_session_info(session: Optional[Dict]) -> Optional[Dict]:
    """Attach computed timeRemaining (seconds) and normalized timestamps to a session dict."""
    if not session:
        return None
    now = utc_now()
    exp_raw = session.get("expiresAt") or session.get("endTime")
    remaining = 0.0
    if session.get("status") == "active" and exp_raw:
        try:
            exp_dt = parse_iso_datetime(exp_raw)
            remaining = max(0.0, (exp_dt - now).total_seconds())
        except ValueError:
            remaining = 0.0
    return {
        **session,
        "timeRemaining": round(remaining, 1),
        "markedCount": int(session.get("markedCount", 0)),
    }


class AttendanceService:
    """Serverless-ready attendance workflow orchestrator."""

    def __init__(self):
        self.camera = None
        self.face_engine: Optional[FaceEngine] = None
        self.recognizer: Optional[FaceRecognizer] = None
        self._ws_clients: Dict[object, Optional[str]] = {}
        self._recognition_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._ai_lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def initialize(self, face_engine: FaceEngine, recognizer: FaceRecognizer) -> None:
        self.face_engine = face_engine
        self.recognizer = recognizer
        logger.info(
            f"AttendanceService bound (camera_mode={settings.CAMERA_MODE}, is_lambda={settings.IS_LAMBDA})"
        )

    def ensure_ai_ready(self) -> Tuple[FaceEngine, FaceRecognizer]:
        """Lazy-initialize InsightFace and sync embeddings from shared repository if stale."""
        with self._ai_lock:
            if self.face_engine is None:
                self.face_engine = FaceEngine(
                    model_name=settings.INSIGHTFACE_MODEL,
                    det_size=(settings.DET_SIZE, settings.DET_SIZE),
                    det_thresh=settings.DET_THRESH,
                )
            if not self.face_engine.is_ready:
                if not self.face_engine.initialize():
                    raise HTTPException(
                        status_code=503,
                        detail="Face recognition engine failed to initialize.",
                    )

            if self.recognizer is None:
                self.recognizer = FaceRecognizer(
                    embeddings_dir=settings.EMBEDDINGS_DIR,
                    similarity_threshold=settings.SIMILARITY_THRESHOLD,
                    bundled_embeddings_dir=settings.BUNDLED_EMBEDDINGS_DIR,
                )

            if not self.recognizer.is_loaded or (
                repo.use_firestore() and self.recognizer.needs_sync(settings.EMBEDDING_CACHE_TTL_SECONDS)
            ):
                self.sync_embeddings()

            return self.face_engine, self.recognizer

    def sync_embeddings(self) -> int:
        """Load disk embeddings + sync shared repository vectors into recognizer."""
        if self.recognizer is None:
            return 0
        self.recognizer.load_embeddings()
        try:
            vectors = repo.get_all_embeddings()
            if vectors:
                self.recognizer.sync_from_vectors(vectors, replace_missing=False)
        except Exception as exc:
            logger.warning(f"Shared embedding sync notice: {exc}")
        return self.recognizer.student_count

    # ── WebSocket Helpers (Local/Docker Mode) ────────────────

    def register_ws_client(self, websocket, session_id: Optional[str] = None) -> None:
        self._ws_clients[websocket] = session_id

    def unregister_ws_client(self, websocket) -> None:
        self._ws_clients.pop(websocket, None)

    async def _broadcast_ws(self, message: Dict, session_id: Optional[str] = None) -> None:
        if not self._ws_clients:
            return
        data = json.dumps(message)
        dead = []
        for ws, client_sid in list(self._ws_clients.items()):
            if session_id and client_sid and client_sid != session_id:
                continue
            try:
                await ws.send_text(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._ws_clients.pop(ws, None)

    def _broadcast_from_thread(self, message: Dict, session_id: Optional[str] = None) -> None:
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(
                self._broadcast_ws(message, session_id=session_id),
                self._loop,
            )

    # ── Session Lifecycle ────────────────────────────────────

    @staticmethod
    def _teacher_id_for_user(user: Dict) -> str:
        return str(user.get("registrationNumber") or user.get("uid") or "").strip()

    def _assert_session_owner(self, session: Dict, user: Dict) -> None:
        if user.get("role") == "admin":
            return
        teacher_id = self._teacher_id_for_user(user)
        if session.get("teacherId") != teacher_id and session.get("teacherId") != user.get("uid"):
            raise HTTPException(
                status_code=403,
                detail="You are not authorized to modify another teacher's attendance session.",
            )

    def start_session(
        self,
        subject_id: str,
        teacher_user: Dict,
        duration_minutes: Optional[int] = None,
        event_loop: Optional[asyncio.AbstractEventLoop] = None,
    ) -> Dict:
        """
        Start a new attendance session for a subject.
        Prevents overlapping sessions for the same teacher or same subject,
        while allowing different teachers/subjects to run concurrently.
        """
        sid = validate_subject_id(subject_id)
        subject = repo.get_subject(sid)
        if not subject:
            raise HTTPException(status_code=404, detail=f"Subject '{sid}' not found.")

        teacher_id = self._teacher_id_for_user(teacher_user)
        if (
            settings.ENFORCE_SUBJECT_TEACHER_OWNERSHIP
            and teacher_user.get("role") != "admin"
            and subject.get("teacherId")
            and subject.get("teacherId") not in {teacher_id, teacher_user.get("uid")}
        ):
            raise HTTPException(
                status_code=403,
                detail=f"You are not assigned to subject '{sid}'.",
            )

        # Check overlapping active sessions (repo.get_sessions lazily expires stale ones!)
        active_sessions = repo.get_sessions(status="active")
        for active in active_sessions:
            if active.get("teacherId") in {teacher_id, teacher_user.get("uid")}:
                raise HTTPException(
                    status_code=409,
                    detail=f"You already have an active session ({active['sessionId']}) for {active['subjectId']}. Stop or submit it first.",
                )
            if active.get("subjectId") == sid:
                raise HTTPException(
                    status_code=409,
                    detail=f"Subject '{sid}' already has an active attendance session ({active['sessionId']}).",
                )

        mins = duration_minutes or settings.SESSION_DURATION_MINUTES
        if mins < 1 or mins > settings.MAX_SESSION_DURATION_MINUTES:
            raise HTTPException(
                status_code=400,
                detail=f"Session duration must be between 1 and {settings.MAX_SESSION_DURATION_MINUTES} minutes.",
            )

        if event_loop is not None:
            self._loop = event_loop

        # Server webcam mode (local dev only)
        if settings.CAMERA_MODE == "server" and not settings.IS_LAMBDA and CameraSource is not None:
            self.ensure_ai_ready()
            self.camera = CameraSource(source=settings.camera_source_parsed)
            if not self.camera.open():
                raise HTTPException(
                    status_code=500,
                    detail="Failed to open server webcam. Switch CAMERA_MODE=browser or check device.",
                )

        now = utc_now()
        expires_at = now + timedelta(minutes=mins)
        session_id = f"session_{now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

        session_doc = {
            "sessionId": session_id,
            "subjectId": sid,
            "subjectName": subject.get("subjectName", sid),
            "topic": subject.get("topic", ""),
            "teacherId": teacher_id,
            "startTime": now.isoformat(),
            "endTime": expires_at.isoformat(),
            "expiresAt": expires_at.isoformat(),
            "durationMinutes": mins,
            "status": "active",
            "markedCount": 0,
        }
        repo.add_session(session_doc)

        if settings.CAMERA_MODE == "server" and not settings.IS_LAMBDA and self.camera is not None:
            self._stop_event.clear()
            self._recognition_thread = threading.Thread(
                target=self._server_recognition_loop,
                args=(session_id,),
                daemon=True,
                name=f"rec-{session_id}",
            )
            self._recognition_thread.start()

        logger.info(f"Started session {session_id} for subject={sid} teacher={teacher_id}")
        return _enrich_session_info(session_doc)

    def stop_session(
        self,
        teacher_user: Dict,
        session_id: Optional[str] = None,
    ) -> Dict:
        """Stop an active session and return current marked students for review."""
        teacher_id = self._teacher_id_for_user(teacher_user)

        if session_id:
            session = repo.get_session(session_id)
        else:
            active_for_teacher = repo.get_sessions(teacher_id=teacher_id, status="active")
            session = active_for_teacher[0] if active_for_teacher else None

        if not session:
            raise HTTPException(status_code=404, detail="No active attendance session found to stop.")

        self._assert_session_owner(session, teacher_user)
        sid = session["sessionId"]

        self._stop_event.set()

        if self._recognition_thread and self._recognition_thread.is_alive():
            self._recognition_thread.join(timeout=3.0)

        if self.camera:
            self.camera.release()
            self.camera = None

        records = repo.get_attendance(session_id=sid)
        present_count = sum(1 for r in records if r.get("status") in {"present", "late"})

        if session.get("status") == "active":
            updated = repo.update_session(
                sid,
                {
                    "status": "stopped",
                    "endTime": utc_now_iso(),
                    "markedCount": present_count,
                },
            )
        else:
            updated = session

        self._broadcast_from_thread({"type": "session_end", "data": records}, session_id=sid)

        return {
            "sessionInfo": _enrich_session_info(updated),
            "results": records,
        }

    def get_active_session_for_user(
        self, user: Dict, session_id: Optional[str] = None
    ) -> Dict:
        """Return status of a specific session or the teacher's active session."""
        if session_id:
            session = repo.get_session(session_id)
            if not session:
                raise HTTPException(status_code=404, detail="Session not found.")
            if user.get("role") == "teacher":
                self._assert_session_owner(session, user)
            records = repo.get_attendance(session_id=session["sessionId"])
            enriched = _enrich_session_info(session)
            return {
                "active": enriched["status"] == "active",
                "session": enriched,
                "results": records,
            }

        teacher_id = (
            self._teacher_id_for_user(user)
            if user.get("role") == "teacher"
            else None
        )
        active = repo.get_sessions(teacher_id=teacher_id, status="active")
        if not active:
            return {"active": False, "session": None, "results": []}

        session = active[0]
        records = repo.get_attendance(session_id=session["sessionId"])
        return {
            "active": True,
            "session": _enrich_session_info(session),
            "results": records,
        }

    # ── Stateless Serverless & WebSocket Frame Recognition ───

    def _run_inference_sync(
        self,
        frame_bytes: bytes,
        session: Dict,
        include_annotated_frame: bool = False,
    ) -> Dict:
        """CPU-bound OpenCV + InsightFace frame recognition executed in threadpool."""
        if len(frame_bytes) > MAX_FRAME_BYTES:
            raise HTTPException(status_code=413, detail="Frame exceeds 5MB limit.")

        np_arr = np.frombuffer(frame_bytes, dtype=np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if frame is None:
            raise HTTPException(status_code=400, detail="Invalid image frame bytes.")

        face_engine, recognizer = self.ensure_ai_ready()
        student_names = StudentService.get_name_map()
        detected_faces = face_engine.detect_faces(frame)

        session_id = session["sessionId"]
        subject_id = session["subjectId"]
        now = utc_now()
        face_results = []
        newly_marked = []

        # Re-check session is still active in case stop_session ran while frame was in flight
        latest_session = repo.get_session(session_id)
        if not latest_session or latest_session.get("status") != "active":
            existing = repo.get_attendance(session_id=session_id)
            return {
                "sessionActive": False,
                "sessionInfo": _enrich_session_info(latest_session or session),
                "frameWidth": int(frame.shape[1]),
                "frameHeight": int(frame.shape[0]),
                "faces": [],
                "newlyMarked": [],
                "recognizedStudents": [
                    {
                        "registrationNumber": r["studentId"],
                        "name": r.get("studentName", r["studentId"]),
                        "confidence": r.get("confidence", 0.0),
                        "time": r.get("time", ""),
                        "status": r.get("status", "present"),
                    }
                    for r in existing
                ],
            }

        for face in detected_faces:
            reg_number, confidence = recognizer.identify(face.embedding)
            is_known = reg_number != "UNKNOWN"
            student_name = student_names.get(reg_number, reg_number)

            face_info = {
                "bbox": face.bbox.tolist(),
                "name": student_name if is_known else "UNKNOWN",
                "registrationNumber": reg_number,
                "confidence": round(float(confidence), 4),
                "is_known": is_known,
            }
            face_results.append(face_info)

            if is_known:
                record_payload = {
                    "studentId": reg_number,
                    "studentName": student_name,
                    "subjectId": subject_id,
                    "sessionId": session_id,
                    "date": now.strftime("%Y-%m-%d"),
                    "time": now.strftime("%H:%M:%S"),
                    "status": "present",
                    "confidence": round(float(confidence), 4),
                    "markedBy": "face_recognition",
                }
                saved_rec, is_new = repo.upsert_attendance_record(record_payload)
                if is_new:
                    newly_marked.append(
                        {
                            "registrationNumber": reg_number,
                            "name": student_name,
                            "confidence": round(float(confidence), 4),
                            "time": saved_rec["time"],
                            "status": "present",
                            "isNew": True,
                        }
                    )

        all_records = repo.get_attendance(session_id=session_id)
        present_count = sum(1 for r in all_records if r.get("status") in {"present", "late"})
        if newly_marked:
            session = repo.update_session(session_id, {"markedCount": present_count}) or session

        response = {
            "sessionActive": True,
            "sessionInfo": _enrich_session_info({**session, "markedCount": present_count}),
            "frameWidth": int(frame.shape[1]),
            "frameHeight": int(frame.shape[0]),
            "faces": face_results,
            "newlyMarked": newly_marked,
            "recognizedStudents": [
                {
                    "registrationNumber": r["studentId"],
                    "name": r.get("studentName", r["studentId"]),
                    "confidence": r.get("confidence", 0.0),
                    "time": r.get("time", ""),
                    "status": r.get("status", "present"),
                }
                for r in all_records
            ],
        }

        if include_annotated_frame:
            annotated = face_engine.draw_results(frame, face_results)
            _, buffer = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 70])
            response["frame"] = base64.b64encode(buffer).decode("utf-8")

        return response

    async def process_frame_bytes(
        self,
        frame_bytes: bytes,
        teacher_user: Dict,
        session_id: Optional[str] = None,
        include_annotated_frame: bool = False,
    ) -> Dict:
        """Stateless HTTP endpoint processor for browser webcam frames (AWS Lambda ready)."""
        teacher_id = self._teacher_id_for_user(teacher_user)

        if session_id:
            session = repo.get_session(session_id)
        else:
            active = repo.get_sessions(teacher_id=teacher_id, status="active")
            session = active[0] if active else None

        if not session:
            raise HTTPException(status_code=404, detail="No active attendance session found.")

        self._assert_session_owner(session, teacher_user)

        if session.get("status") != "active":
            records = repo.get_attendance(session_id=session["sessionId"])
            return {
                "sessionActive": False,
                "expired": session.get("status") == "expired",
                "sessionInfo": _enrich_session_info(session),
                "faces": [],
                "newlyMarked": [],
                "recognizedStudents": [
                    {
                        "registrationNumber": r["studentId"],
                        "name": r.get("studentName", r["studentId"]),
                        "confidence": r.get("confidence", 0.0),
                        "time": r.get("time", ""),
                        "status": r.get("status", "present"),
                    }
                    for r in records
                ],
            }

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            self._run_inference_sync,
            frame_bytes,
            session,
            include_annotated_frame,
        )

    async def process_browser_frame(
        self,
        frame_bytes: bytes,
        session_id: Optional[str] = None,
        teacher_user: Optional[Dict] = None,
    ) -> None:
        """WebSocket frame handler delegating to the same recognition pipeline."""
        try:
            if teacher_user:
                res = await self.process_frame_bytes(
                    frame_bytes=frame_bytes,
                    teacher_user=teacher_user,
                    session_id=session_id,
                    include_annotated_frame=True,
                )
            else:
                active = repo.get_sessions(status="active")
                if not active:
                    return
                loop = asyncio.get_running_loop()
                res = await loop.run_in_executor(
                    None, self._run_inference_sync, frame_bytes, active[0], True
                )

            sid = res["sessionInfo"]["sessionId"]
            if not res.get("sessionActive", True):
                await self._broadcast_ws(
                    {"type": "session_end", "data": res.get("recognizedStudents", [])},
                    session_id=sid,
                )
                return

            for item in res.get("newlyMarked", []):
                await self._broadcast_ws(
                    {"type": "student_recognized", "data": item},
                    session_id=sid,
                )

            await self._broadcast_ws(
                {
                    "type": "frame",
                    "data": {
                        "frame": res.get("frame"),
                        "faces": res.get("faces", []),
                        "sessionInfo": res.get("sessionInfo"),
                    },
                },
                session_id=sid,
            )
        except Exception as exc:
            logger.error(f"WebSocket frame processing error: {exc}")

    def _server_recognition_loop(self, session_id: str) -> None:
        """Background loop only used when CAMERA_MODE=server locally."""
        import time

        frame_count = 0
        while not self._stop_event.is_set():
            session = repo.get_session(session_id)
            if not session or session.get("status") != "active":
                break
            if not self.camera or not self.camera.is_opened():
                break

            ret, frame = self.camera.read_frame()
            if not ret or frame is None:
                time.sleep(0.03)
                continue

            frame_count += 1
            if frame_count % 3 != 0:
                time.sleep(0.03)
                continue

            _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
            res = self._run_inference_sync(buf.tobytes(), session, include_annotated_frame=True)
            for item in res.get("newlyMarked", []):
                self._broadcast_from_thread(
                    {"type": "student_recognized", "data": item}, session_id=session_id
                )
            self._broadcast_from_thread(
                {
                    "type": "frame",
                    "data": {
                        "frame": res.get("frame"),
                        "faces": res.get("faces", []),
                        "sessionInfo": res.get("sessionInfo"),
                    },
                },
                session_id=session_id,
            )
            time.sleep(0.05)

    # ── Manual Override & Idempotent Session Finalization ────

    def mark_manual(
        self,
        registration_number: str,
        subject_id: str,
        teacher_user: Dict,
        session_id: Optional[str] = None,
        status: str = "present",
    ) -> Dict:
        """Manually mark a student's attendance in an unfinalized session (idempotent)."""
        reg = validate_registration_number(registration_number, role="student")
        sid = validate_subject_id(subject_id)

        student = repo.get_student(reg)
        if not student:
            raise HTTPException(status_code=404, detail=f"Student '{reg}' not found.")

        subject = repo.get_subject(sid)
        if not subject:
            raise HTTPException(status_code=404, detail=f"Subject '{sid}' not found.")

        teacher_id = self._teacher_id_for_user(teacher_user)
        now = utc_now()

        if session_id:
            session = repo.get_session(session_id)
            if not session:
                raise HTTPException(status_code=404, detail="Session not found.")
            self._assert_session_owner(session, teacher_user)
            if session.get("status") == "completed":
                raise HTTPException(
                    status_code=409,
                    detail="Cannot modify attendance after the session has been finalized.",
                )
        else:
            # Find teacher's active/latest stopped session for this subject, else create manual session
            existing = [
                s
                for s in repo.get_sessions(teacher_id=teacher_id, subject_id=sid)
                if s.get("status") in {"active", "stopped", "expired"}
            ]
            if existing:
                session = existing[0]
            else:
                new_sid = f"manual_{now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
                session = repo.add_session(
                    {
                        "sessionId": new_sid,
                        "subjectId": sid,
                        "teacherId": teacher_id,
                        "startTime": now.isoformat(),
                        "endTime": now.isoformat(),
                        "expiresAt": now.isoformat(),
                        "durationMinutes": settings.SESSION_DURATION_MINUTES,
                        "status": "stopped",
                        "markedCount": 0,
                    }
                )

        target_session_id = session["sessionId"]
        record_payload = {
            "studentId": reg,
            "studentName": student.get("name", reg),
            "subjectId": sid,
            "sessionId": target_session_id,
            "date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M:%S"),
            "status": status,
            "confidence": 1.0,
            "markedBy": f"manual:{teacher_id}",
        }
        saved_rec, is_new = repo.upsert_attendance_record(record_payload)

        records = repo.get_attendance(session_id=target_session_id)
        present_count = sum(1 for r in records if r.get("status") in {"present", "late"})
        repo.update_session(target_session_id, {"markedCount": present_count})

        recognized_entry = {
            "registrationNumber": reg,
            "name": student.get("name", reg),
            "confidence": 1.0,
            "time": saved_rec["time"],
            "status": status,
            "isNew": is_new,
        }
        self._broadcast_from_thread(
            {"type": "student_recognized", "data": recognized_entry},
            session_id=target_session_id,
        )

        return {
            "sessionId": target_session_id,
            "student": recognized_entry,
            "isNew": is_new,
            "markedCount": present_count,
        }

    def submit_session(
        self,
        subject_id: str,
        records: List[Dict],
        teacher_user: Dict,
        session_id: Optional[str] = None,
        mark_absent_remaining: bool = False,
    ) -> Dict:
        """
        Idempotently finalize an attendance session:
        - Prevents creating duplicate sessions or duplicate student records
        - Prevents double-counting completedClasses on retry/double-click
        """
        sid = validate_subject_id(subject_id)
        subject = repo.get_subject(sid)
        if not subject:
            raise HTTPException(status_code=404, detail=f"Subject '{sid}' not found.")

        teacher_id = self._teacher_id_for_user(teacher_user)
        now = utc_now()

        session = None
        if session_id:
            session = repo.get_session(session_id)
            if not session:
                raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
            self._assert_session_owner(session, teacher_user)
            if session.get("status") == "completed":
                raise HTTPException(
                    status_code=409,
                    detail="Attendance session has already been finalized and submitted.",
                )
        else:
            # Reuse teacher's unfinalized session for this subject if active/stopped
            unfinalized = [
                s
                for s in repo.get_sessions(teacher_id=teacher_id, subject_id=sid)
                if s.get("status") in {"active", "stopped", "expired"}
            ]
            if unfinalized:
                session = unfinalized[0]
            else:
                new_sid = f"session_{now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
                session = repo.add_session(
                    {
                        "sessionId": new_sid,
                        "subjectId": sid,
                        "teacherId": teacher_id,
                        "startTime": now.isoformat(),
                        "endTime": now.isoformat(),
                        "expiresAt": now.isoformat(),
                        "durationMinutes": settings.SESSION_DURATION_MINUTES,
                        "status": "stopped",
                        "markedCount": 0,
                    }
                )

        target_sid = session["sessionId"]

        # Stop running camera if still active
        if session.get("status") == "active":
            self._stop_event.set()
            if self.camera:
                self.camera.release()
                self.camera = None

        student_map = {s["registrationNumber"]: s for s in repo.get_all_students()}
        date_str = now.strftime("%Y-%m-%d")
        time_str = now.strftime("%H:%M:%S")

        # Upsert any submitted records deterministically (idempotent)
        for item in records:
            reg = str(
                item.get("registrationNumber") or item.get("studentId") or ""
            ).strip()
            if not reg:
                continue
            reg = validate_registration_number(reg, role="student")
            student_obj = student_map.get(reg)
            if not student_obj:
                raise HTTPException(
                    status_code=404,
                    detail=f"Cannot submit record for unknown student '{reg}'.",
                )
            repo.upsert_attendance_record(
                {
                    "studentId": reg,
                    "studentName": student_obj.get("name") or item.get("name") or reg,
                    "subjectId": sid,
                    "sessionId": target_sid,
                    "date": date_str,
                    "time": item.get("time") or time_str,
                    "status": item.get("status") or "present",
                    "confidence": round(float(item.get("confidence", 1.0)), 4),
                    "markedBy": item.get("markedBy") or f"submit:{teacher_id}",
                }
            )

        # Optionally record absent status for unmarked registered students
        if mark_absent_remaining:
            existing_ids = {
                r["studentId"] for r in repo.get_attendance(session_id=target_sid)
            }
            for reg, student_obj in student_map.items():
                if reg not in existing_ids:
                    repo.upsert_attendance_record(
                        {
                            "studentId": reg,
                            "studentName": student_obj.get("name", reg),
                            "subjectId": sid,
                            "sessionId": target_sid,
                            "date": date_str,
                            "time": time_str,
                            "status": "absent",
                            "confidence": 0.0,
                            "markedBy": f"system_finalize:{teacher_id}",
                        }
                    )

        all_records = repo.get_attendance(session_id=target_sid)
        present_count = sum(1 for r in all_records if r.get("status") in {"present", "late"})

        repo.update_session(
            target_sid,
            {
                "status": "completed",
                "endTime": now.isoformat(),
                "submittedAt": now.isoformat(),
                "markedCount": present_count,
            },
        )
        completed_classes = repo.increment_completed_classes(session["teacherId"])

        return {
            "sessionId": target_sid,
            "markedCount": present_count,
            "totalRecords": len(all_records),
            "completedClasses": completed_classes,
        }

    # ── Queries & Accurate Statistics ────────────────────────

    def get_history(
        self,
        subject_id: Optional[str] = None,
        student_id: Optional[str] = None,
        date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> List[Dict]:
        return repo.get_attendance(
            subject_id=subject_id,
            student_id=student_id,
            date=date,
            session_id=session_id,
        )

    def get_sessions(
        self,
        teacher_id: Optional[str] = None,
        subject_id: Optional[str] = None,
    ) -> List[Dict]:
        return repo.get_sessions(teacher_id=teacher_id, subject_id=subject_id)

    def get_student_attendance_stats(self, student_id: str) -> Dict:
        """
        Compute accurate overall and per-subject attendance stats for a student:
        - Includes ALL subjects (even those with 0 attendance by this student!)
        - Counts conducted/finalized sessions per subject
        - Deduplicates attendance records by (subjectId, sessionId)
        """
        reg = validate_registration_number(student_id, role="student")
        records = repo.get_attendance(student_id=reg)
        subjects = repo.get_all_subjects()
        all_sessions = repo.get_sessions()

        conducted_sessions_by_subject: Dict[str, Set[str]] = {}
        for s in all_sessions:
            if s.get("status") in {"completed", "stopped", "expired"}:
                sid = s.get("subjectId", "unknown")
                conducted_sessions_by_subject.setdefault(sid, set()).add(s["sessionId"])

        # Deduplicate attended sessions per subject
        attended_by_subject: Dict[str, Set[str]] = {}
        for r in records:
            if r.get("status", "present") in {"present", "late"}:
                sid = r.get("subjectId", "unknown")
                sess_key = r.get("sessionId") or r.get("id") or f"{r.get('date')}_{r.get('time')}"
                attended_by_subject.setdefault(sid, set()).add(sess_key)

        subject_name_map = {s["subjectId"]: s.get("subjectName", s["subjectId"]) for s in subjects}
        all_subject_ids = set(subject_name_map.keys()) | set(conducted_sessions_by_subject.keys()) | set(attended_by_subject.keys())

        subject_stats: Dict[str, Dict] = {}
        total_present = 0
        total_sessions = 0

        for sid in sorted(all_subject_ids):
            s_name = subject_name_map.get(sid, sid)
            conducted_count = len(conducted_sessions_by_subject.get(sid, set()))
            present_count = len(attended_by_subject.get(sid, set()))
            effective_total = max(conducted_count, present_count)
            pct = round((present_count / effective_total) * 100, 1) if effective_total > 0 else 0.0

            subject_stats[s_name] = {
                "subjectId": sid,
                "subjectName": s_name,
                "present": present_count,
                "total": effective_total,
                "percentage": pct,
            }
            total_present += present_count
            total_sessions += effective_total

        overall = round((total_present / total_sessions) * 100, 1) if total_sessions > 0 else 0.0

        return {
            "overall": overall,
            "totalPresent": total_present,
            "totalSessions": total_sessions,
            "subjects": subject_stats,
            "recentRecords": records[:25],
        }


attendance_service = AttendanceService()
