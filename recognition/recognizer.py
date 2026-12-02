"""
Face Recognizer
================
Thread-safe in-memory embedding store supporting:
- Local .npy files (including read-only bundled embeddings in AWS Lambda)
- Remote/database embedding vector sync (Firestore / LocalStore) with TTL refresh
- Cosine similarity matching
"""

import logging
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


class FaceRecognizer:
    """Identifies detected faces using cosine similarity against stored 512-d embeddings."""

    def __init__(
        self,
        embeddings_dir: str,
        similarity_threshold: float = 0.5,
        bundled_embeddings_dir: Optional[str] = None,
    ):
        self.embeddings_dir = Path(embeddings_dir)
        self.bundled_embeddings_dir = Path(bundled_embeddings_dir) if bundled_embeddings_dir else None
        self.similarity_threshold = similarity_threshold

        self._lock = threading.RLock()
        self._embeddings_db: Dict[str, np.ndarray] = {}
        self._loaded = False
        self._last_sync_ts: float = 0.0

    def load_embeddings(self) -> int:
        """Load all .npy embedding files from bundled & writable directories."""
        with self._lock:
            self._embeddings_db.clear()
            dirs_to_scan: List[Path] = []
            if self.bundled_embeddings_dir and self.bundled_embeddings_dir.exists():
                dirs_to_scan.append(self.bundled_embeddings_dir)
            if self.embeddings_dir.exists() and self.embeddings_dir != self.bundled_embeddings_dir:
                dirs_to_scan.append(self.embeddings_dir)

            for d in dirs_to_scan:
                for npy_file in d.glob("*.npy"):
                    try:
                        reg_number = npy_file.stem
                        embedding = np.load(str(npy_file)).astype(np.float32)
                        norm = np.linalg.norm(embedding)
                        if norm > 0:
                            self._embeddings_db[reg_number] = embedding / norm
                    except Exception as exc:
                        logger.error(f"Failed to load embedding {npy_file.name}: {exc}")

            self._loaded = True
            self._last_sync_ts = time.monotonic()
            logger.info(f"Loaded {len(self._embeddings_db)} embeddings from disk")
            return len(self._embeddings_db)

    def sync_from_vectors(self, vectors: Dict[str, List[float]], replace_missing: bool = False) -> int:
        """
        Merge or sync 512-d float vectors fetched from shared DB (Firestore/S3)
        into the in-memory recognizer cache.
        """
        with self._lock:
            if replace_missing:
                self._embeddings_db.clear()
            for reg_number, vec in vectors.items():
                try:
                    arr = np.asarray(vec, dtype=np.float32)
                    norm = np.linalg.norm(arr)
                    if norm > 0:
                        self._embeddings_db[reg_number] = arr / norm
                except Exception as exc:
                    logger.warning(f"Invalid embedding vector for {reg_number}: {exc}")
            self._loaded = True
            self._last_sync_ts = time.monotonic()
            return len(self._embeddings_db)

    def set_embedding(self, reg_number: str, embedding: np.ndarray) -> None:
        with self._lock:
            arr = np.asarray(embedding, dtype=np.float32)
            norm = np.linalg.norm(arr)
            if norm > 0:
                self._embeddings_db[reg_number] = arr / norm
            self._loaded = True

    def remove_embedding(self, reg_number: str) -> None:
        with self._lock:
            self._embeddings_db.pop(reg_number, None)

    def needs_sync(self, ttl_seconds: int = 30) -> bool:
        with self._lock:
            if not self._loaded:
                return True
            return (time.monotonic() - self._last_sync_ts) >= ttl_seconds

    def reload_embeddings(self) -> int:
        return self.load_embeddings()

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    @property
    def student_count(self) -> int:
        with self._lock:
            return len(self._embeddings_db)

    @property
    def registered_students(self) -> list:
        with self._lock:
            return sorted(self._embeddings_db.keys())

    def _cosine_similarity(self, embedding1: np.ndarray, embedding2: np.ndarray) -> float:
        dot_product = float(np.dot(embedding1, embedding2))
        norm1 = float(np.linalg.norm(embedding1))
        norm2 = float(np.linalg.norm(embedding2))
        if norm1 == 0.0 or norm2 == 0.0:
            return 0.0
        return dot_product / (norm1 * norm2)

    def identify(self, embedding: np.ndarray) -> Tuple[str, float]:
        """Identify a face embedding against stored embeddings."""
        with self._lock:
            if not self._embeddings_db:
                return "UNKNOWN", 0.0

            best_match = "UNKNOWN"
            best_score = 0.0
            for reg_number, stored_embedding in self._embeddings_db.items():
                similarity = self._cosine_similarity(embedding, stored_embedding)
                if similarity > best_score:
                    best_score = similarity
                    best_match = reg_number

        if best_score >= self.similarity_threshold:
            return best_match, best_score
        return "UNKNOWN", best_score
