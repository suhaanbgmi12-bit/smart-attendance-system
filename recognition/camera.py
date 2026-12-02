"""
USB Webcam Camera Module
=========================
Provides a thread-safe USB webcam interface using OpenCV.

Only a local webcam index (integer) is supported.
Browser-based webcam streaming is handled separately via WebSocket frames.

Thread-safe frame capture is provided for non-blocking reads.
"""

import cv2
import logging
import platform
import threading
import time
from typing import Optional, Tuple
import numpy as np

logger = logging.getLogger(__name__)


class CameraSource:
    """
    USB webcam camera abstraction.

    Supports a physical camera index (integer, default 0).
    Used only in local/server mode where a physical camera is attached.
    In cloud deployments, camera input comes from the browser via WebSocket.

    Usage:
        cam = CameraSource(source=0)   # First USB webcam
        cam = CameraSource(source=1)   # Second USB webcam
    """

    def __init__(
        self,
        source: int = 0,
        width: int = 640,
        height: int = 480,
        fps: int = 30,
    ):
        """
        Initialize USB webcam source.

        Args:
            source: Camera device index (integer).
            width: Desired frame width.
            height: Desired frame height.
            fps: Desired frames per second.
        """
        self.source = int(source)  # Always an integer index
        self.width = width
        self.height = height
        self.fps = fps

        self._capture: Optional[cv2.VideoCapture] = None
        self._lock = threading.Lock()
        self._frame: Optional[np.ndarray] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._frame_count = 0

    def open(self) -> bool:
        """
        Open the USB webcam connection.

        Returns:
            True if camera opened successfully, False otherwise.
        """
        try:
            logger.info(f"Opening USB webcam at index: {self.source}")

            # Use DirectShow backend on Windows for lower latency;
            # fall back to default backend on Linux/macOS (Docker containers).
            if platform.system() == "Windows":
                self._capture = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
            else:
                self._capture = cv2.VideoCapture(self.source)

            if not self._capture.isOpened():
                logger.error(f"Failed to open webcam at index: {self.source}")
                return False

            # Configure resolution and frame rate
            self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            self._capture.set(cv2.CAP_PROP_FPS, self.fps)

            # Start background frame capture thread
            self._running = True
            self._thread = threading.Thread(target=self._capture_loop, daemon=True)
            self._thread.start()

            logger.info(
                f"Webcam opened successfully. Resolution: {self.width}x{self.height}"
            )
            return True

        except Exception as e:
            logger.error(f"Error opening webcam: {e}")
            return False

    def _capture_loop(self) -> None:
        """Background thread that continuously captures frames."""
        while self._running:
            if self._capture and self._capture.isOpened():
                ret, frame = self._capture.read()
                if ret:
                    with self._lock:
                        self._frame = frame
                        self._frame_count += 1
                else:
                    logger.warning("Failed to read frame from camera")
                    time.sleep(0.1)  # Brief pause before retry
            else:
                time.sleep(0.1)

    def read_frame(self) -> Tuple[bool, Optional[np.ndarray]]:
        """
        Read the latest captured frame (thread-safe).

        Returns:
            Tuple of (success: bool, frame: np.ndarray or None)
        """
        with self._lock:
            if self._frame is not None:
                return True, self._frame.copy()
            return False, None

    def is_opened(self) -> bool:
        """Check if camera is currently open and active."""
        return (
            self._capture is not None
            and self._capture.isOpened()
            and self._running
        )

    def release(self) -> None:
        """Release camera resources and stop capture thread."""
        logger.info("Releasing camera resources")
        self._running = False

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)

        if self._capture:
            self._capture.release()
            self._capture = None

        self._frame = None
        self._frame_count = 0
        logger.info("Camera released successfully")

    def __del__(self):
        """Destructor — ensure resources are released."""
        self.release()
