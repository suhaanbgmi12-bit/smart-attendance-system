import { useState, useEffect, useRef, useCallback } from 'react';
import { recognizeFrame } from '../services/attendanceService';

function resolveTransportMode() {
  const explicit = (import.meta.env.VITE_TRANSPORT_MODE || '').trim().toLowerCase();
  if (explicit === 'http' || explicit === 'ws') return explicit;
  const apiUrl = (import.meta.env.VITE_API_BASE_URL || '').trim();
  const wsUrl = (import.meta.env.VITE_WS_URL || '').trim();
  if (apiUrl && !apiUrl.startsWith('/') && !wsUrl) return 'http';
  return 'http';
}

export function useAttendance() {
  const transportMode = resolveTransportMode();

  const [currentFrame, setCurrentFrame] = useState(null);
  const [detectedFaces, setDetectedFaces] = useState([]);
  const [frameSize, setFrameSize] = useState({ width: 640, height: 480 });
  const [framesScanned, setFramesScanned] = useState(0);
  const [recognizedStudents, setRecognizedStudents] = useState([]);
  const [sessionInfo, setSessionInfo] = useState(null);
  const [cameraError, setCameraError] = useState(null);

  const wsRef = useRef(null);
  const localVideoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);
  const frameIntervalRef = useRef(null);
  const inFlightRef = useRef(false);
  const activeSessionIdRef = useRef(null);

  const mergeRecognized = useCallback((incomingList = []) => {
    setRecognizedStudents((prev) => {
      const map = new Map(prev.map((s) => [s.registrationNumber, s]));
      for (const item of incomingList) {
        if (!item?.registrationNumber) continue;
        if (!map.has(item.registrationNumber)) {
          map.set(item.registrationNumber, item);
        }
      }
      return Array.from(map.values());
    });
  }, []);

  const addRecognizedStudent = useCallback((student) => {
    if (!student?.registrationNumber) return;
    setRecognizedStudents((prev) => {
      const filtered = prev.filter((s) => s.registrationNumber !== student.registrationNumber);
      return [student, ...filtered];
    });
  }, []);

  const connect = useCallback((sessionId = null) => {
    if (transportMode === 'http') {
      return;
    }

    const token = localStorage.getItem('smartattend_token');
    if (!token) {
      return;
    }

    const explicitWs = (import.meta.env.VITE_WS_URL || '').trim();
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const baseWs = explicitWs || `${protocol}//${window.location.host}/ws/attendance`;
    const params = new URLSearchParams({ token });
    if (sessionId) params.set('sessionId', sessionId);
    const wsUrl = `${baseWs}?${params.toString()}`;

    if (wsRef.current) {
      wsRef.current.close();
    }

    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;
    ws.binaryType = 'arraybuffer';

    ws.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data);
        switch (message.type) {
          case 'frame':
            setCurrentFrame(message.data.frame || null);
            setDetectedFaces(message.data.faces || []);
            if (message.data.sessionInfo) {
              setSessionInfo(message.data.sessionInfo);
            }
            break;
          case 'student_recognized':
            addRecognizedStudent(message.data);
            break;
          case 'session_end':
            setCurrentFrame(null);
            setDetectedFaces([]);
            break;
          default:
            break;
        }
      } catch {
        // ignore non-JSON
      }
    };

    ws.onerror = (err) => console.error('WebSocket error:', err);
  }, [transportMode, addRecognizedStudent]);

  const disconnect = useCallback(() => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
  }, []);

  const startBrowserCamera = useCallback(async (sessionId = null) => {
    setCameraError(null);
    setFramesScanned(0);
    activeSessionIdRef.current = sessionId;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
        audio: false,
      });

      streamRef.current = stream;

      if (localVideoRef.current) {
        localVideoRef.current.srcObject = stream;
        await localVideoRef.current.play().catch(() => {});
      }

      const canvas = document.createElement('canvas');
      canvasRef.current = canvas;

      const intervalMs = transportMode === 'http' ? 220 : 120;

      frameIntervalRef.current = setInterval(() => {
        const video = localVideoRef.current;
        if (!video || video.readyState < 2 || !video.videoWidth || !video.videoHeight) return;
        const sid = activeSessionIdRef.current;
        if (!sid) return;

        // Preserve natural webcam aspect ratio (never squish 16:9 into 4:3)
        const targetW = Math.min(640, video.videoWidth);
        const targetH = Math.round((video.videoHeight / video.videoWidth) * targetW);
        if (canvas.width !== targetW || canvas.height !== targetH) {
          canvas.width = targetW;
          canvas.height = targetH;
          setFrameSize({ width: targetW, height: targetH });
        }

        const ctx = canvas.getContext('2d');
        ctx.drawImage(video, 0, 0, targetW, targetH);

        if (transportMode === 'ws') {
          const ws = wsRef.current;
          if (!ws || ws.readyState !== WebSocket.OPEN) return;
          canvas.toBlob(
            (blob) => {
              if (!blob) return;
              blob.arrayBuffer().then((buf) => {
                if (ws.readyState === WebSocket.OPEN) {
                  ws.send(buf);
                }
              });
            },
            'image/jpeg',
            0.8
          );
          return;
        }

        if (inFlightRef.current) return;
        inFlightRef.current = true;

        canvas.toBlob(
          async (blob) => {
            if (!blob) {
              inFlightRef.current = false;
              return;
            }
            try {
              const data = await recognizeFrame(sid, blob, false);
              setFramesScanned((c) => c + 1);
              if (data.frameWidth && data.frameHeight) {
                setFrameSize({ width: data.frameWidth, height: data.frameHeight });
              }
              setDetectedFaces(data.faces || []);
              if (data.sessionInfo) {
                setSessionInfo(data.sessionInfo);
              }
              if (Array.isArray(data.recognizedStudents) && data.recognizedStudents.length > 0) {
                mergeRecognized(data.recognizedStudents);
              } else if (Array.isArray(data.newlyMarked) && data.newlyMarked.length > 0) {
                mergeRecognized(data.newlyMarked);
              }
              if (data.sessionActive === false) {
                if (frameIntervalRef.current) {
                  clearInterval(frameIntervalRef.current);
                  frameIntervalRef.current = null;
                }
              }
            } catch (err) {
              console.warn('Frame recognition error:', err?.response?.data?.detail || err.message);
            } finally {
              inFlightRef.current = false;
            }
          },
          'image/jpeg',
          0.8
        );
      }, intervalMs);

      return true;
    } catch (err) {
      const msg =
        err.name === 'NotAllowedError'
          ? 'Camera permission denied. Please allow camera access in your browser.'
          : err.name === 'NotFoundError'
          ? 'No camera found. Please connect a USB webcam.'
          : `Camera error: ${err.message}`;
      setCameraError(msg);
      throw new Error(msg);
    }
  }, [transportMode, mergeRecognized]);

  const setActiveSessionId = useCallback((sessionId) => {
    activeSessionIdRef.current = sessionId;
  }, []);

  const stopBrowserCamera = useCallback(() => {
    activeSessionIdRef.current = null;
    inFlightRef.current = false;
    setDetectedFaces([]);

    if (frameIntervalRef.current) {
      clearInterval(frameIntervalRef.current);
      frameIntervalRef.current = null;
    }

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }

    if (localVideoRef.current) {
      localVideoRef.current.srcObject = null;
    }
  }, []);

  const resetSession = useCallback(() => {
    setRecognizedStudents([]);
    setCurrentFrame(null);
    setDetectedFaces([]);
    setFramesScanned(0);
    setSessionInfo(null);
    setCameraError(null);
  }, []);

  useEffect(() => {
    return () => {
      stopBrowserCamera();
      disconnect();
    };
  }, [stopBrowserCamera, disconnect]);

  return {
    transportMode,
    currentFrame,
    detectedFaces,
    frameSize,
    framesScanned,
    recognizedStudents,
    sessionInfo,
    cameraError,
    localVideoRef,
    setSessionInfo,
    setActiveSessionId,
    addRecognizedStudent,
    mergeRecognized,
    connect,
    disconnect,
    startBrowserCamera,
    stopBrowserCamera,
    resetSession,
  };
}
