"""
Smart Attendance System - Recognition Engine
=============================================
AI-powered face recognition module using InsightFace.
"""

from .camera import CameraSource
from .face_engine import FaceEngine
from .embedding_generator import EmbeddingGenerator
from .recognizer import FaceRecognizer

__all__ = [
    "CameraSource",
    "FaceEngine",
    "EmbeddingGenerator",
    "FaceRecognizer",
]
