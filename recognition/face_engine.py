"""
Face Engine — InsightFace Wrapper
==================================
Handles face detection and 512-dimensional embedding extraction
using InsightFace models (buffalo_sc / buffalo_l).

Optimized for both local GPU/CPU and serverless AWS Lambda containers:
- Thread-safe lazy initialization
- Automatically selects available ONNX Runtime providers (CUDA if available, else CPU)
- Supports in-memory image bytes decoding (no required disk writes)
"""

import logging
import os
import threading
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class DetectedFace:
    """Represents a single detected face in a frame."""

    bbox: np.ndarray          # [x1, y1, x2, y2]
    embedding: np.ndarray     # 512-d normalized vector
    confidence: float         # Detection confidence score
    landmark: np.ndarray      # Facial landmarks


class FaceEngine:
    """InsightFace-based face detection and embedding extraction engine."""

    def __init__(
        self,
        model_name: str = "buffalo_sc",
        det_size: tuple = (640, 640),
        det_thresh: float = 0.5,
        ctx_id: int = -1,
    ):
        self.model_name = model_name
        self.det_size = det_size
        self.det_thresh = det_thresh
        self.ctx_id = ctx_id
        self._app = None
        self._initialized = False
        self._init_lock = threading.Lock()

    def initialize(self) -> bool:
        """Load and prepare the InsightFace model (thread-safe, idempotent)."""
        if self._initialized and self._app is not None:
            return True

        with self._init_lock:
            if self._initialized and self._app is not None:
                return True

            try:
                import onnxruntime as ort
                from insightface.app import FaceAnalysis

                available = set(ort.get_available_providers())
                providers = (
                    ["CUDAExecutionProvider", "CPUExecutionProvider"]
                    if "CUDAExecutionProvider" in available
                    else ["CPUExecutionProvider"]
                )
                ctx_id = 0 if "CUDAExecutionProvider" in available else -1

                logger.info(
                    f"Initializing FaceEngine model='{self.model_name}' "
                    f"(det_size={self.det_size}, providers={providers})"
                )

                root_dir = os.environ.get("INSIGHTFACE_HOME") or os.path.expanduser("~/.insightface")
                self._app = FaceAnalysis(name=self.model_name, root=root_dir, providers=providers)
                self._app.prepare(
                    ctx_id=ctx_id,
                    det_size=self.det_size,
                    det_thresh=self.det_thresh,
                )
                self._initialized = True
                logger.info("FaceEngine initialized successfully")
                return True

            except Exception as exc:
                logger.error(f"Failed to initialize FaceEngine: {exc}")
                self._initialized = False
                return False

    @property
    def is_ready(self) -> bool:
        return self._initialized and self._app is not None

    def detect_faces(self, frame: np.ndarray) -> List[DetectedFace]:
        """Detect all faces in a BGR frame and extract embeddings."""
        if not self.is_ready:
            logger.error("FaceEngine not initialized. Call initialize() first.")
            return []

        try:
            faces = self._app.get(frame)
            detected = []
            for face in faces:
                detected.append(
                    DetectedFace(
                        bbox=face.bbox.astype(int),
                        embedding=face.normed_embedding,
                        confidence=float(face.det_score),
                        landmark=(
                            face.landmark_2d_106
                            if hasattr(face, "landmark_2d_106")
                            else face.kps
                        ),
                    )
                )
            return detected
        except Exception as exc:
            logger.error(f"Face detection error: {exc}")
            return []

    def get_embedding_from_bytes(self, image_bytes: bytes) -> Optional[np.ndarray]:
        """Extract largest face embedding directly from raw image bytes."""
        if not self.is_ready:
            logger.error("FaceEngine not initialized.")
            return None

        try:
            np_arr = np.frombuffer(image_bytes, dtype=np.uint8)
            img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
            if img is None:
                return None

            faces = self._app.get(img)
            if not faces:
                return None

            largest_face = max(
                faces,
                key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]),
            )
            return largest_face.normed_embedding
        except Exception as exc:
            logger.error(f"Embedding extraction error from bytes: {exc}")
            return None

    def get_embedding_from_image(self, image_path: str) -> Optional[np.ndarray]:
        """Extract face embedding from an image file path."""
        if not self.is_ready:
            logger.error("FaceEngine not initialized.")
            return None

        try:
            img = cv2.imread(image_path)
            if img is None:
                logger.warning(f"Could not read image: {image_path}")
                return None

            faces = self._app.get(img)
            if not faces:
                logger.warning(f"No face detected in: {image_path}")
                return None

            largest_face = max(
                faces,
                key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]),
            )
            return largest_face.normed_embedding
        except Exception as exc:
            logger.error(f"Embedding extraction error for {image_path}: {exc}")
            return None

    def draw_results(
        self,
        frame: np.ndarray,
        faces: List[Dict[str, Any]],
    ) -> np.ndarray:
        """Draw bounding boxes and labels on a frame."""
        annotated = frame.copy()

        for face_info in faces:
            bbox = face_info["bbox"]
            name = face_info.get("name", "UNKNOWN")
            confidence = face_info.get("confidence", 0.0)
            is_known = face_info.get("is_known", False)

            x1, y1, x2, y2 = int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3])
            color = (0, 200, 0) if is_known else (0, 0, 220)
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

            label = f"{name} ({confidence:.1%})" if is_known else "UNKNOWN"
            (label_w, label_h), _ = cv2.getTextSize(
                label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 1
            )
            cv2.rectangle(
                annotated,
                (x1, max(0, y1 - label_h - 10)),
                (x1 + label_w + 5, y1),
                color,
                -1,
            )
            cv2.putText(
                annotated,
                label,
                (x1 + 2, max(label_h + 2, y1 - 5)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )

        return annotated
