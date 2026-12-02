"""
Embedding Generator
====================
Scans the dataset directory and generates per-student face embeddings.

For each student folder (named by Registration Number), it:
1. Reads all images
2. Extracts face embeddings using InsightFace
3. Averages them into a single representative embedding
4. Saves as embeddings/<reg_number>.npy

Skips regeneration if the .npy file is newer than all source images.
"""

import logging
import numpy as np
from pathlib import Path
from typing import Dict, List, Optional

from .face_engine import FaceEngine

logger = logging.getLogger(__name__)


class EmbeddingGenerator:
    """
    Generates and manages face embeddings from the student dataset.

    Dataset structure:
        dataset/
            23CE001/
                1.jpg
                2.jpg
            23CE002/
                1.jpg
    """

    # Supported image extensions
    SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

    def __init__(
        self,
        dataset_dir: str,
        embeddings_dir: str,
        face_engine: FaceEngine,
        force_regenerate: bool = False,
    ):
        """
        Initialize the embedding generator.

        Args:
            dataset_dir: Path to the dataset root directory.
            embeddings_dir: Path to save generated .npy embedding files.
            face_engine: Initialized FaceEngine instance.
            force_regenerate: If True, regenerate all embeddings regardless of cache.
        """
        self.dataset_dir = Path(dataset_dir)
        self.embeddings_dir = Path(embeddings_dir)
        self.face_engine = face_engine
        self.force_regenerate = force_regenerate

        # Ensure embeddings directory exists
        self.embeddings_dir.mkdir(parents=True, exist_ok=True)

    def _get_student_folders(self) -> List[Path]:
        """Get all valid student folders in the dataset directory."""
        if not self.dataset_dir.exists():
            logger.warning(f"Dataset directory does not exist: {self.dataset_dir}")
            return []

        folders = [
            d for d in self.dataset_dir.iterdir()
            if d.is_dir() and not d.name.startswith(".")
        ]
        logger.info(f"Found {len(folders)} student folders in dataset")
        return sorted(folders)

    def _get_image_files(self, folder: Path) -> List[Path]:
        """Get all supported image files from a student folder."""
        images = [
            f for f in folder.iterdir()
            if f.is_file() and f.suffix.lower() in self.SUPPORTED_EXTENSIONS
        ]
        return sorted(images)

    def _needs_regeneration(self, student_folder: Path, embedding_path: Path) -> bool:
        """
        Check if embedding needs to be regenerated.

        Returns True if:
        - force_regenerate is set
        - .npy file doesn't exist
        - Any source image is newer than the .npy file
        """
        if self.force_regenerate:
            return True

        if not embedding_path.exists():
            return True

        embedding_mtime = embedding_path.stat().st_mtime
        images = self._get_image_files(student_folder)

        for img in images:
            if img.stat().st_mtime > embedding_mtime:
                return True

        return False

    def generate_embedding_for_student(
        self, student_folder: Path
    ) -> Optional[np.ndarray]:
        """
        Generate averaged embedding for a single student.

        Args:
            student_folder: Path to the student's image folder.

        Returns:
            Averaged 512-d embedding vector, or None if no valid faces found.
        """
        reg_number = student_folder.name
        images = self._get_image_files(student_folder)

        if not images:
            logger.warning(f"No images found for student {reg_number}")
            return None

        embeddings = []
        for img_path in images:
            embedding = self.face_engine.get_embedding_from_image(str(img_path))
            if embedding is not None:
                embeddings.append(embedding)

        if not embeddings:
            logger.warning(
                f"No valid face embeddings extracted for student {reg_number} "
                f"from {len(images)} images"
            )
            return None

        # Average all embeddings and normalize
        avg_embedding = np.mean(embeddings, axis=0)
        avg_embedding = avg_embedding / np.linalg.norm(avg_embedding)

        logger.info(
            f"Generated embedding for {reg_number} from "
            f"{len(embeddings)}/{len(images)} images"
        )
        return avg_embedding

    def generate_all(self) -> Dict[str, str]:
        """
        Scan dataset and generate embeddings for all students.

        Returns:
            Dict mapping registration numbers to embedding file paths.
        """
        logger.info("=" * 60)
        logger.info("Starting embedding generation")
        logger.info(f"Dataset directory: {self.dataset_dir}")
        logger.info(f"Embeddings directory: {self.embeddings_dir}")
        logger.info("=" * 60)

        student_folders = self._get_student_folders()
        results: Dict[str, str] = {}
        generated_count = 0
        skipped_count = 0
        failed_count = 0

        for folder in student_folders:
            reg_number = folder.name
            embedding_path = self.embeddings_dir / f"{reg_number}.npy"

            # Check if regeneration is needed
            if not self._needs_regeneration(folder, embedding_path):
                logger.info(f"[SKIP] {reg_number} — embedding is up-to-date")
                results[reg_number] = str(embedding_path)
                skipped_count += 1
                continue

            # Generate embedding
            embedding = self.generate_embedding_for_student(folder)
            if embedding is not None:
                np.save(str(embedding_path), embedding)
                results[reg_number] = str(embedding_path)
                generated_count += 1
                logger.info(f"[DONE] {reg_number} → {embedding_path.name}")
            else:
                failed_count += 1
                logger.error(f"[FAIL] {reg_number} — no faces extracted")

        logger.info("=" * 60)
        logger.info(
            f"Embedding generation complete: "
            f"{generated_count} generated, "
            f"{skipped_count} skipped, "
            f"{failed_count} failed"
        )
        logger.info("=" * 60)

        return results
