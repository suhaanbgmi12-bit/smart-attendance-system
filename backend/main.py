"""
Smart Attendance System — FastAPI Application
===============================================
Production-ready, serverless-compatible FastAPI entry point.
Supports both:
- AWS Lambda + API Gateway HTTP API (via backend/lambda_handler.py + Mangum)
- Uvicorn / Docker container server (HTTP + authenticated WebSocket streaming)
"""

import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# Ensure project root is on sys.path so 'recognition' and 'backend' resolve uniformly
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import settings
from backend.firebase.firebase_init import initialize_firebase, is_firebase_initialized
from backend.routes import admin, attendance, auth, students, subjects
from backend.services.attendance_service import attendance_service
from backend.services.auth_service import verify_token_string
from backend.services.repository import repo
from backend.utils.security import SecurityHeadersAndRateLimitMiddleware
from recognition.embedding_generator import EmbeddingGenerator
from recognition.face_engine import FaceEngine
from recognition.recognizer import FaceRecognizer

# ── Logging Setup (CloudWatch-safe stdout + optional local file) ──

_log_handlers = [logging.StreamHandler(sys.stdout)]
if settings.ENABLE_FILE_LOGGING and not settings.IS_LAMBDA:
    try:
        log_dir = Path(settings.LOG_DIR)
        log_dir.mkdir(parents=True, exist_ok=True)
        _log_handlers.append(logging.FileHandler(log_dir / "app.log", encoding="utf-8"))
    except OSError:
        pass

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=_log_handlers,
)
logger = logging.getLogger(__name__)

# ── Global AI Components (Lazy-Ready for Lambda Cold Starts) ──

face_engine = FaceEngine(
    model_name=settings.INSIGHTFACE_MODEL,
    det_size=(settings.DET_SIZE, settings.DET_SIZE),
    det_thresh=settings.DET_THRESH,
)
recognizer = FaceRecognizer(
    embeddings_dir=settings.EMBEDDINGS_DIR,
    similarity_threshold=settings.SIMILARITY_THRESHOLD,
    bundled_embeddings_dir=settings.BUNDLED_EMBEDDINGS_DIR,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    logger.info(
        f"Starting {settings.APP_NAME} v{settings.APP_VERSION} "
        f"(env={settings.APP_ENV}, lambda={settings.IS_LAMBDA})"
    )

    # Validate JWT secret early (fail-fast in production)
    _ = settings.resolved_jwt_secret

    # Initialize Firebase if credentials are present
    try:
        initialize_firebase()
    except FileNotFoundError as exc:
        if settings.STORAGE_BACKEND.lower() == "firestore" or settings.is_production:
            logger.error(f"Firebase initialization failed: {exc}")
        else:
            logger.info("Firebase credentials not found; running with LocalStore.")
    except Exception as exc:
        logger.warning(f"Firebase initialization notice: {exc}")

    repo.ensure_defaults()
    attendance_service.initialize(face_engine, recognizer)

    if settings.PRELOAD_AI_ON_STARTUP:
        logger.info("Preloading Face Recognition Engine...")
        if face_engine.initialize():
            dataset_path = Path(settings.DATASET_DIR)
            if dataset_path.exists():
                generator = EmbeddingGenerator(
                    dataset_dir=settings.DATASET_DIR,
                    embeddings_dir=settings.EMBEDDINGS_DIR,
                    face_engine=face_engine,
                )
                generator.generate_all()
            count = attendance_service.sync_embeddings()
            logger.info(f"Recognizer preloaded with {count} student embeddings")
        else:
            logger.error("Face engine preload failed; will retry lazily on demand.")
    else:
        # Load cached/bundled embeddings cheaply without initializing ONNX runtime yet
        count = attendance_service.sync_embeddings()
        logger.info(f"Lazy AI mode active; {count} embeddings synced.")

    yield

    logger.info("Shutting down application...")
    if attendance_service.camera:
        attendance_service.camera.release()


# ── FastAPI Application ──────────────────────────────────────

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Enterprise-grade AI Smart Attendance System",
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    lifespan=lifespan,
    redirect_slashes=False,
)

# Security headers & rate limiting (outermost custom middleware)
app.add_middleware(SecurityHeadersAndRateLimitMiddleware)

# Strict CORS policy
cors_kwargs = {
    "allow_origins": settings.cors_origins_list,
    "allow_credentials": True,
    "allow_methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    "allow_headers": ["Authorization", "Content-Type", "X-Request-ID"],
    "expose_headers": ["X-Request-ID", "Content-Disposition"],
}
if settings.CORS_ORIGIN_REGEX:
    cors_kwargs["allow_origin_regex"] = settings.CORS_ORIGIN_REGEX

app.add_middleware(CORSMiddleware, **cors_kwargs)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled exception on {request.method} {request.url.path}: {exc}")
    detail = str(exc) if settings.DEBUG else "An internal server error occurred."
    return JSONResponse(status_code=500, content={"detail": detail, "success": False})


# Include routers
app.include_router(auth.router)
app.include_router(attendance.router)
app.include_router(students.router)
app.include_router(subjects.router)
app.include_router(admin.router)


# ── Authenticated WebSocket Endpoint (Docker / Local Mode) ───

@app.websocket("/ws/attendance")
async def websocket_attendance(websocket: WebSocket):
    """
    Authenticated WebSocket endpoint for live attendance streaming.
    Requires ?token=<jwt> belonging to a teacher or admin.
    """
    token = websocket.query_params.get("token", "")
    session_id = websocket.query_params.get("sessionId")

    try:
        user = await verify_token_string(token)
        if user.get("role") not in {"teacher", "admin"}:
            await websocket.close(code=1008, reason="Forbidden")
            return
    except Exception:
        await websocket.close(code=1008, reason="Unauthorized")
        return

    await websocket.accept()
    attendance_service.register_ws_client(websocket, session_id=session_id)
    logger.info(f"Authenticated WebSocket connected (user={user['uid']}, session={session_id})")

    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.receive":
                if message.get("bytes"):
                    await attendance_service.process_browser_frame(
                        message["bytes"],
                        session_id=session_id,
                        teacher_user=user,
                    )
                elif message.get("text"):
                    logger.debug(f"WebSocket control message received from {user['uid']}")
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception as exc:
        logger.error(f"WebSocket error: {exc}")
    finally:
        attendance_service.unregister_ws_client(websocket)


# ── Health Check & Root ──────────────────────────────────────

@app.get("/api/health")
async def health_check():
    """Fast, side-effect-free health check endpoint for load balancers & cold-start probes."""
    active_sessions = repo.get_sessions(status="active")
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
        "storage_backend": "firestore" if is_firebase_initialized() and repo.use_firestore() else "local",
        "camera_mode": settings.CAMERA_MODE,
        "face_engine_ready": face_engine.is_ready,
        "embeddings_loaded": recognizer.student_count,
        "active_sessions": len(active_sessions),
    }


@app.get("/")
async def root():
    """Root endpoint — serves built SPA in container mode, or API metadata in API-only mode."""
    dist_dir = Path(settings.FRONTEND_DIST_DIR)
    index_html = dist_dir / "index.html"
    if index_html.exists():
        return FileResponse(str(index_html))
    return {
        "message": f"{settings.APP_NAME} API",
        "version": settings.APP_VERSION,
        "health": "/api/health",
    }


# ── Static Frontend Mount (Single-Container Docker Mode) ─────
_dist_dir = Path(settings.FRONTEND_DIST_DIR)
if _dist_dir.exists() and (_dist_dir / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(_dist_dir / "assets")), name="assets")

    @app.get("/{full_path:path}")
    async def spa_fallback(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("ws/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        index_html = _dist_dir / "index.html"
        if index_html.exists():
            return FileResponse(str(index_html))
        return {"detail": "Frontend not built yet"}
