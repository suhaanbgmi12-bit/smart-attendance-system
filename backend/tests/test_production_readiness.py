"""
Production-Readiness Test Suite
===============================
Covers authentication, JWT security, RBAC/IDOR, input/upload validation,
CSV formula neutralization, overlapping classes, lazy session timeouts,
duplicate prevention, idempotent finalization, and stateless HTTP recognition.
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import cv2
import numpy as np

# Configure isolated test environment BEFORE importing backend.main
TEST_TMP_DIR = tempfile.TemporaryDirectory()
TEST_ROOT = Path(TEST_TMP_DIR.name)

os.environ["APP_ENV"] = "test"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["PRELOAD_AI_ON_STARTUP"] = "false"
os.environ["ENABLE_FILE_LOGGING"] = "false"
os.environ["RATE_LIMIT_ENABLED"] = "true"
os.environ["RATE_LIMIT_LOGIN_MAX"] = "100"
os.environ["RATE_LIMIT_API_MAX"] = "500"
os.environ["LOGIN_LOCKOUT_THRESHOLD"] = "4"
os.environ["LOGIN_LOCKOUT_SECONDS"] = "60"
os.environ["JWT_SECRET_KEY"] = "test-super-secret-jwt-key-minimum-32-chars!"
os.environ["LOCAL_DB_PATH"] = str(TEST_ROOT / "test_db.json")
os.environ["DATASET_DIR"] = str(TEST_ROOT / "dataset")
os.environ["EMBEDDINGS_DIR"] = str(TEST_ROOT / "embeddings")
os.environ["LOG_DIR"] = str(TEST_ROOT / "logs")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.main import app
from backend.services.local_store import local_store
from backend.services.repository import repo
from backend.utils.security import hash_password, login_tracker, rate_limiter
from recognition.face_engine import DetectedFace


def _make_jpeg_bytes(width: int = 120, height: int = 120) -> bytes:
    img = np.zeros((height, width, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


class ProductionReadinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_cm = TestClient(app)
        cls.client = cls.client_cm.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_cm.__exit__(None, None, None)
        TEST_TMP_DIR.cleanup()

    def setUp(self):
        rate_limiter.reset()
        login_tracker.reset()
        db_file = TEST_ROOT / "test_db.json"
        if db_file.exists():
            db_file.unlink()
        local_store.reset_path(db_file, seed=True)

        # Add second professor & subject for concurrency / ownership tests
        local_store.upsert_professor({
            "uid": "54321",
            "registrationNumber": "54321",
            "name": "Prof. Second",
            "department": "AI & ML",
            "email": "54321@faculty.school.com",
            "passwordHash": hash_password("Second@1234"),
            "role": "teacher",
            "assignedClasses": 20,
            "completedClasses": 0,
        })
        local_store.upsert_subject({
            "subjectId": "CS302",
            "subjectName": "Machine Learning",
            "teacherId": "54321",
            "code": "CS302",
        })

    def _login(self, user_id: str, password: str) -> str:
        res = self.client.post(
            "/api/auth/login-dynamic",
            json={"id": user_id, "password": password},
        )
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertIn("token", data)
        return data["token"]

    def _auth_header(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    # ── 1. Security & Authentication ─────────────────────────

    def test_rejects_legacy_forged_tokens(self):
        for fake in ("local-admin-admin", "demo-teacher-token", "local-student-12401883"):
            res = self.client.get("/api/auth/me", headers=self._auth_header(fake))
            self.assertEqual(res.status_code, 401)

    def test_rejects_admin_universal_password_backdoor(self):
        # Professor 12345 must NOT log in with password 'admin'
        res = self.client.post("/api/auth/login-dynamic", json={"id": "12345", "password": "admin"})
        self.assertEqual(res.status_code, 401)

        # Unknown 7-digit ID must NOT log in with password 'admin'
        res2 = self.client.post("/api/auth/login-dynamic", json={"id": "9999999", "password": "admin"})
        self.assertEqual(res2.status_code, 401)

        # Real bcrypt-verified passwords succeed
        token = self._login("12345", "Ritesh@1234")
        me = self.client.get("/api/auth/me", headers=self._auth_header(token))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["role"], "teacher")

    def test_brute_force_login_lockout(self):
        for _ in range(4):
            res = self.client.post(
                "/api/auth/login-dynamic",
                json={"id": "12401883", "password": "WrongPassword!"},
            )
            self.assertEqual(res.status_code, 401)
        locked_res = self.client.post(
            "/api/auth/login-dynamic",
            json={"id": "12401883", "password": "Chandni@1234"},
        )
        self.assertEqual(locked_res.status_code, 429)

    def test_password_change_flow(self):
        token = self._login("12407347", "Aman@1234")
        res = self.client.post(
            "/api/auth/change-password",
            headers=self._auth_header(token),
            json={"currentPassword": "Aman@1234", "newPassword": "AmanNew@5678"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        # Old password fails, new password works
        old_res = self.client.post("/api/auth/login-dynamic", json={"id": "12407347", "password": "Aman@1234"})
        self.assertEqual(old_res.status_code, 401)
        new_token = self._login("12407347", "AmanNew@5678")
        self.assertTrue(len(new_token) > 20)

    # ── 2. RBAC, IDOR & No Password Leaks ────────────────────

    def test_admin_endpoints_protected_and_no_password_leak(self):
        # Unauthenticated
        self.assertEqual(self.client.get("/api/admin/users").status_code, 401)

        # Teacher & student forbidden from /api/admin/*
        teacher_token = self._login("12345", "Ritesh@1234")
        student_token = self._login("12401883", "Chandni@1234")
        self.assertEqual(
            self.client.get("/api/admin/users", headers=self._auth_header(teacher_token)).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/admin/users", headers=self._auth_header(student_token)).status_code,
            403,
        )

        # Admin succeeds and receives NO password / passwordHash fields
        admin_token = self._login("admin", "admin")
        res = self.client.get("/api/admin/users", headers=self._auth_header(admin_token))
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        for s in payload["students"]:
            self.assertNotIn("password", s)
            self.assertNotIn("passwordHash", s)
        for p in payload["professors"]:
            self.assertNotIn("password", p)
            self.assertNotIn("passwordHash", p)

    def test_student_idor_blocked(self):
        student_token = self._login("12401883", "Chandni@1234")
        headers = self._auth_header(student_token)

        # Cannot list all students
        self.assertEqual(self.client.get("/api/students/", headers=headers).status_code, 403)
        # Cannot read another student's profile or stats
        self.assertEqual(self.client.get("/api/students/12407347", headers=headers).status_code, 403)
        self.assertEqual(self.client.get("/api/attendance/stats/12407347", headers=headers).status_code, 403)
        # Can read own profile & stats
        self.assertEqual(self.client.get("/api/students/12401883", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/api/attendance/stats/12401883", headers=headers).status_code, 200)

        # Teacher cannot query another teacher's stats
        teacher_token = self._login("12345", "Ritesh@1234")
        self.assertEqual(
            self.client.get(
                "/api/attendance/professor-stats/54321",
                headers=self._auth_header(teacher_token),
            ).status_code,
            403,
        )

    def test_websocket_requires_teacher_or_admin_jwt(self):
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect("/ws/attendance"):
                pass

        student_token = self._login("12401883", "Chandni@1234")
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(f"/ws/attendance?token={student_token}"):
                pass

    # ── 3. Input Validation, Upload Security & CSV Safety ────

    def test_upload_and_path_traversal_validation(self):
        admin_token = self._login("admin", "admin")
        headers = self._auth_header(admin_token)

        # Invalid registration number (path traversal attempt)
        res_bad_id = self.client.post(
            "/api/admin/add-student",
            headers=headers,
            data={
                "name": "Bad User",
                "registrationNumber": "../hack",
                "password": "StrongPass@123",
            },
        )
        self.assertEqual(res_bad_id.status_code, 400)

        # Disallowed file extension (.exe)
        res_bad_file = self.client.post(
            "/api/admin/add-student",
            headers=headers,
            data={
                "name": "Valid Name",
                "registrationNumber": "12409999",
                "password": "StrongPass@123",
            },
            files=[("photos", ("payload.exe", b"MZ...", "application/octet-stream"))],
        )
        self.assertEqual(res_bad_file.status_code, 400)

    def test_csv_formula_injection_neutralized(self):
        teacher_token = self._login("12345", "Ritesh@1234")
        local_store.upsert_student({
            "registrationNumber": "12408888",
            "name": "=CMD|'/C calc'!A0",
            "passwordHash": hash_password("Test@12345"),
        })
        local_store.upsert_attendance_record({
            "studentId": "12408888",
            "studentName": "=CMD|'/C calc'!A0",
            "subjectId": "IOT301",
            "sessionId": "session_csv_test",
            "date": "2026-11-12",
            "time": "10:00:00",
            "status": "present",
            "confidence": 0.99,
        })
        csv_res = self.client.get(
            "/api/attendance/export?date=2026-11-12",
            headers=self._auth_header(teacher_token),
        )
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("'=CMD|'/C calc'!A0", csv_res.text)

    # ── 4. Overlapping Classes, Lazy Expiry & Idempotency ────

    def test_overlapping_classes_and_concurrent_different_subjects(self):
        t1_headers = self._auth_header(self._login("12345", "Ritesh@1234"))
        t2_headers = self._auth_header(self._login("54321", "Second@1234"))

        # Teacher 1 starts IOT301
        r1 = self.client.post("/api/attendance/start", headers=t1_headers, json={"subjectId": "IOT301"})
        self.assertEqual(r1.status_code, 200, r1.text)
        s1_id = r1.json()["session"]["sessionId"]

        # Same teacher cannot start another concurrent session
        r1_dup = self.client.post("/api/attendance/start", headers=t1_headers, json={"subjectId": "IOT301"})
        self.assertEqual(r1_dup.status_code, 409)

        # Different teacher CAN start CS302 simultaneously!
        r2 = self.client.post("/api/attendance/start", headers=t2_headers, json={"subjectId": "CS302"})
        self.assertEqual(r2.status_code, 200, r2.text)

        # Teacher 2 cannot start IOT301 (not assigned + active)
        r2_other = self.client.post("/api/attendance/start", headers=t2_headers, json={"subjectId": "IOT301"})
        self.assertIn(r2_other.status_code, (403, 409))

        # Stop teacher 1 session
        stop_res = self.client.post("/api/attendance/stop", headers=t1_headers, json={"sessionId": s1_id})
        self.assertEqual(stop_res.status_code, 200)

    def test_lazy_session_timeout_expiration(self):
        t1_headers = self._auth_header(self._login("12345", "Ritesh@1234"))
        start_res = self.client.post("/api/attendance/start", headers=t1_headers, json={"subjectId": "IOT301"})
        sid = start_res.json()["session"]["sessionId"]

        # Simulate expired timestamp across serverless cold start
        past = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
        repo.update_session(sid, {"expiresAt": past, "endTime": past})

        status_res = self.client.get(f"/api/attendance/status?sessionId={sid}", headers=t1_headers)
        self.assertEqual(status_res.status_code, 200)
        self.assertFalse(status_res.json()["active"])
        self.assertEqual(status_res.json()["session"]["status"], "expired")

    def test_duplicate_prevention_idempotent_submit_and_accurate_stats(self):
        t1_headers = self._auth_header(self._login("12345", "Ritesh@1234"))
        t2_headers = self._auth_header(self._login("54321", "Second@1234"))

        # Start session 1 (IOT301)
        start_res = self.client.post("/api/attendance/start", headers=t1_headers, json={"subjectId": "IOT301"})
        sid1 = start_res.json()["session"]["sessionId"]

        # Manual mark same student twice -> deduplicated
        m1 = self.client.post(
            "/api/attendance/mark-manual",
            headers=t1_headers,
            json={"registrationNumber": "12401883", "subjectId": "IOT301", "sessionId": sid1},
        )
        self.assertEqual(m1.status_code, 200)
        self.assertTrue(m1.json()["isNew"])

        m2 = self.client.post(
            "/api/attendance/mark-manual",
            headers=t1_headers,
            json={"registrationNumber": "12401883", "subjectId": "IOT301", "sessionId": sid1},
        )
        self.assertEqual(m2.status_code, 200)
        self.assertFalse(m2.json()["isNew"])
        self.assertEqual(m2.json()["markedCount"], 1)

        # Submit session 1 -> updates existing session, completedClasses=1
        sub1 = self.client.post(
            "/api/attendance/session/submit",
            headers=t1_headers,
            json={"sessionId": sid1, "subjectId": "IOT301", "records": []},
        )
        self.assertEqual(sub1.status_code, 200, sub1.text)
        self.assertEqual(sub1.json()["sessionId"], sid1)
        self.assertEqual(sub1.json()["completedClasses"], 1)

        # Re-submitting same session is blocked with 409 (prevents duplicate increment!)
        sub_dup = self.client.post(
            "/api/attendance/session/submit",
            headers=t1_headers,
            json={"sessionId": sid1, "subjectId": "IOT301", "records": []},
        )
        self.assertEqual(sub_dup.status_code, 409)

        # Run a second finalized session for IOT301 where 12401883 is ABSENT
        start2 = self.client.post("/api/attendance/start", headers=t1_headers, json={"subjectId": "IOT301"})
        sid2 = start2.json()["session"]["sessionId"]
        self.client.post(
            "/api/attendance/session/submit",
            headers=t1_headers,
            json={
                "sessionId": sid2,
                "subjectId": "IOT301",
                "records": [{"registrationNumber": "12407347", "status": "present"}],
            },
        )

        # Also run a finalized session for CS302 where 12401883 did NOT attend
        start_cs = self.client.post("/api/attendance/start", headers=t2_headers, json={"subjectId": "CS302"})
        sid_cs = start_cs.json()["session"]["sessionId"]
        self.client.post(
            "/api/attendance/session/submit",
            headers=t2_headers,
            json={
                "sessionId": sid_cs,
                "subjectId": "CS302",
                "records": [{"registrationNumber": "12407347", "status": "present"}],
            },
        )

        # Verify stats for 12401883 include BOTH IOT301 (1/2 = 50%) and CS302 (0/1 = 0%), overall = 1/3 = 33.3%
        s_headers = self._auth_header(self._login("12401883", "Chandni@1234"))
        stats_res = self.client.get("/api/attendance/stats/12401883", headers=s_headers)
        self.assertEqual(stats_res.status_code, 200)
        stats = stats_res.json()["stats"]
        self.assertEqual(stats["totalPresent"], 1)
        self.assertEqual(stats["totalSessions"], 3)
        self.assertEqual(stats["overall"], 33.3)
        self.assertEqual(stats["subjects"]["Machine Learning"]["present"], 0)
        self.assertEqual(stats["subjects"]["Machine Learning"]["total"], 1)

    # ── 5. Stateless HTTP Frame Recognition (Lambda Mode) ────

    def test_stateless_http_recognize_frame_deduplicates(self):
        t1_headers = self._auth_header(self._login("12345", "Ritesh@1234"))
        start_res = self.client.post("/api/attendance/start", headers=t1_headers, json={"subjectId": "IOT301"})
        sid = start_res.json()["session"]["sessionId"]

        mock_engine = MagicMock()
        mock_engine.is_ready = True
        mock_engine.detect_faces.return_value = [
            DetectedFace(
                bbox=np.array([10, 10, 80, 80]),
                embedding=np.ones(512, dtype=np.float32),
                confidence=0.98,
                landmark=np.zeros((5, 2)),
            )
        ]
        mock_recognizer = MagicMock()
        mock_recognizer.identify.return_value = ("12407347", 0.89)

        jpeg = _make_jpeg_bytes()
        with patch(
            "backend.services.attendance_service.attendance_service.ensure_ai_ready",
            return_value=(mock_engine, mock_recognizer),
        ):
            r1 = self.client.post(
                "/api/attendance/recognize-frame",
                headers=t1_headers,
                data={"sessionId": sid},
                files={"file": ("frame.jpg", jpeg, "image/jpeg")},
            )
            self.assertEqual(r1.status_code, 200, r1.text)
            d1 = r1.json()
            self.assertTrue(d1["sessionActive"])
            self.assertEqual(len(d1["newlyMarked"]), 1)
            self.assertEqual(d1["newlyMarked"][0]["registrationNumber"], "12407347")

            # Second identical frame must NOT create a duplicate record
            r2 = self.client.post(
                "/api/attendance/recognize-frame",
                headers=t1_headers,
                data={"sessionId": sid},
                files={"file": ("frame.jpg", jpeg, "image/jpeg")},
            )
            self.assertEqual(r2.status_code, 200)
            d2 = r2.json()
            self.assertEqual(len(d2["newlyMarked"]), 0)
            self.assertEqual(len(d2["recognizedStudents"]), 1)

    # ── 6. AWS Lambda Mangum Handler ─────────────────────────

    def test_lambda_handler_warmup_and_http_api_v2(self):
        from backend.lambda_handler import handler

        # 1. EventBridge warmup ping returns immediately
        warmup_resp = handler({"source": "aws.events", "warmup": True}, None)
        self.assertEqual(warmup_resp["statusCode"], 200)
        self.assertEqual(warmup_resp["body"], "warm")

        # 2. API Gateway HTTP API v2 event routed to /api/health
        apigw_event = {
            "version": "2.0",
            "routeKey": "GET /api/health",
            "rawPath": "/api/health",
            "rawQueryString": "",
            "headers": {"host": "api.example.com"},
            "requestContext": {
                "http": {
                    "method": "GET",
                    "path": "/api/health",
                    "protocol": "HTTP/1.1",
                    "sourceIp": "203.0.113.10",
                    "userAgent": "test-client",
                },
                "stage": "$default",
            },
            "isBase64Encoded": False,
        }
        lambda_resp = handler(apigw_event, None)
        self.assertEqual(lambda_resp["statusCode"], 200)
        import json
        body = json.loads(lambda_resp["body"])
        self.assertEqual(body["status"], "healthy")
        self.assertEqual(lambda_resp["headers"]["x-content-type-options"], "nosniff")

    # ── 7. Admin Add Student + Photo Training + Login + Recognition ──

    def test_admin_add_student_with_photo_trains_and_enables_login(self):
        admin_headers = self._auth_header(self._login("admin", "admin"))
        sample_img = Path(__file__).resolve().parent.parent.parent / "dataset" / "12407347" / "1.jpeg"
        img_bytes = sample_img.read_bytes()

        from backend.services.attendance_service import attendance_service
        # Ensure real FaceEngine initializes cleanly for photo training + recognition
        attendance_service.ensure_ai_ready()

        add_res = self.client.post(
            "/api/admin/add-student",
            headers=admin_headers,
            data={
                "name": "Test Student",
                "registrationNumber": "12409901",
                "password": "Pass@1234",
                "branch": "IoT",
                "semester": "5th",
            },
            files=[("photos", ("face.jpg", img_bytes, "image/jpeg"))],
        )
        self.assertEqual(add_res.status_code, 200, add_res.text)
        payload = add_res.json()
        self.assertTrue(payload["trained"])
        self.assertEqual(payload["photoCount"], 1)
        self.assertEqual(payload["student"]["registrationNumber"], "12409901")

        # Newly created student can sign in with their ID + password
        stu_token = self._login("12409901", "Pass@1234")
        me_res = self.client.get("/api/auth/me", headers=self._auth_header(stu_token))
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.json()["registrationNumber"], "12409901")

    def test_teacher_create_and_launch_scheduled_class(self):
        t1_headers = self._auth_header(self._login("12345", "Ritesh@1234"))
        t2_headers = self._auth_header(self._login("54321", "Second@1234"))

        # Reject invalid time window (endTime <= startTime)
        bad_res = self.client.post(
            "/api/subjects/",
            headers=t1_headers,
            json={
                "subjectName": "Computer Networks",
                "topic": "TCP Congestion Control",
                "classDate": "2026-11-12",
                "startTime": "11:00",
                "endTime": "10:00",
            },
        )
        self.assertEqual(bad_res.status_code, 400, bad_res.text)

        # Create scheduled 1-hour class without providing subjectId
        create_res = self.client.post(
            "/api/subjects/",
            headers=t1_headers,
            json={
                "subjectName": "Computer Networks",
                "topic": "TCP Congestion Control",
                "classDate": "2026-11-12",
                "startTime": "10:00",
                "endTime": "11:00",
            },
        )
        self.assertEqual(create_res.status_code, 200, create_res.text)
        sub = create_res.json()["subject"]
        sid = sub["subjectId"]
        self.assertEqual(sub["subjectName"], "Computer Networks")
        self.assertEqual(sub["topic"], "TCP Congestion Control")
        self.assertEqual(sub["classDate"], "2026-11-12")
        self.assertEqual(sub["startTime"], "10:00")
        self.assertEqual(sub["endTime"], "11:00")
        self.assertEqual(sub["durationMinutes"], 60)
        self.assertEqual(sub["teacherId"], "12345")

        # Launch attendance session for newly created class
        start_res = self.client.post(
            "/api/attendance/start",
            headers=t1_headers,
            json={"subjectId": sid},
        )
        self.assertEqual(start_res.status_code, 200, start_res.text)
        self.assertEqual(start_res.json()["session"]["topic"], "TCP Congestion Control")

        # Another teacher cannot delete t1's class
        forbid_del = self.client.delete(f"/api/subjects/{sid}", headers=t2_headers)
        self.assertEqual(forbid_del.status_code, 403)

        # Owning teacher can delete their class
        own_del = self.client.delete(f"/api/subjects/{sid}", headers=t1_headers)
        self.assertEqual(own_del.status_code, 200, own_del.text)


if __name__ == "__main__":
    unittest.main()

