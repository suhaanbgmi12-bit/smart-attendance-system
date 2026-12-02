import { useState, useEffect, useCallback } from 'react';
import {
  Box,
  Typography,
  Button,
  Card,
  CardContent,
  Grid,
  Alert,
  Snackbar,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Chip,
  CircularProgress,
} from '@mui/material';
import {
  Stop as StopIcon,
  PlayArrow as PlayIcon,
  CheckCircle as CheckIcon,
  Download as DownloadIcon,
  Send as SubmitIcon,
  ArrowBack as BackIcon,
  History as HistoryIcon,
} from '@mui/icons-material';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { useAttendance } from '../hooks/useAttendance';
import {
  startAttendance,
  stopAttendance,
  getSessionStatus,
  markStudentManual,
  exportAttendanceCSV,
  submitAttendanceSession,
} from '../services/attendanceService';
import { getStudents, getSubjects } from '../services/studentService';
import LiveFeed from '../components/LiveFeed';
import CountdownTimer from '../components/CountdownTimer';
import RecognizedList from '../components/RecognizedList';

export default function AttendanceSession() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user } = useAuth();
  const {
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
  } = useAttendance();

  const [subjects, setSubjects] = useState([]);
  const [subjectId, setSubjectId] = useState(location.state?.subjectId || '');
  const [activeSessionId, setLocalActiveSessionId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [submitLoading, setSubmitLoading] = useState(false);
  const [error, setError] = useState('');
  const [sessionStarted, setSessionStarted] = useState(false);
  const [sessionStopped, setSessionStopped] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [submitSuccess, setSubmitSuccess] = useState('');
  const [manualSuccess, setManualSuccess] = useState('');
  const [snackbar, setSnackbar] = useState({ open: false, message: '' });
  const [registeredStudents, setRegisteredStudents] = useState([]);

  useEffect(() => {
    if (!user) return;
    const teacherId = user.role === 'admin' ? undefined : (user.registrationNumber || user.uid);

    async function fetchData() {
      try {
        const res = await getSubjects(teacherId);
        const list = res.subjects || [];
        setSubjects(list);
        if (!location.state?.subjectId && list.length > 0) {
          setSubjectId(list[0].subjectId);
        }
      } catch (err) {
        console.warn('Failed to load subjects:', err);
      }

      try {
        const studRes = await getStudents();
        if (studRes?.students) {
          setRegisteredStudents(
            studRes.students.map((s) => ({
              reg: s.registrationNumber,
              name: s.name,
            }))
          );
        }
      } catch (err) {
        console.warn('Failed to load student roster:', err);
      }

      // Restore active session if teacher refreshed mid-session
      try {
        const statusRes = await getSessionStatus();
        if (statusRes?.active && statusRes.session) {
          const sess = statusRes.session;
          setLocalActiveSessionId(sess.sessionId);
          setActiveSessionId(sess.sessionId);
          setSubjectId(sess.subjectId);
          setSessionInfo(sess);
          setSessionStarted(true);
          if (Array.isArray(statusRes.results) && statusRes.results.length > 0) {
            mergeRecognized(
              statusRes.results.map((r) => ({
                registrationNumber: r.studentId,
                name: r.studentName || r.studentId,
                confidence: r.confidence || 0,
                time: r.time || '',
                status: r.status || 'present',
              }))
            );
          }
        }
      } catch {
        // No active session
      }
    }

    fetchData();
  }, [user, location.state, setActiveSessionId, setSessionInfo, mergeRecognized]);

  useEffect(() => {
    if (recognizedStudents.length > 0) {
      const latest = recognizedStudents[0];
      setSnackbar({
        open: true,
        message: `${latest.name} (${latest.registrationNumber}) marked present`,
      });
    }
  }, [recognizedStudents.length]);

  useEffect(() => {
    return () => {
      stopBrowserCamera();
      disconnect();
    };
  }, [stopBrowserCamera, disconnect]);

  const handleStart = async () => {
    if (!subjectId) {
      setError('Please select a subject first.');
      return;
    }

    setLoading(true);
    setError('');
    setSubmitSuccess('');
    setSubmitted(false);
    setSessionStopped(false);

    let startedSessionId = null;
    try {
      resetSession();
      const startRes = await startAttendance(subjectId);
      const sess = startRes.session;
      startedSessionId = sess.sessionId;

      setLocalActiveSessionId(startedSessionId);
      setActiveSessionId(startedSessionId);
      setSessionInfo(sess);

      if (transportMode === 'ws') {
        connect(startedSessionId);
      }

      await startBrowserCamera(startedSessionId);
      setSessionStarted(true);
      setSnackbar({ open: true, message: 'Live facial recognition session started!' });
    } catch (err) {
      const msg = err.response?.data?.detail || err.message || 'Failed to start attendance session';
      setError(msg);
      stopBrowserCamera();
      if (startedSessionId) {
        try {
          await stopAttendance(startedSessionId);
        } catch {
          // ignore cleanup failure
        }
        setLocalActiveSessionId(null);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleStop = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      stopBrowserCamera();
      disconnect();
      const res = await stopAttendance(activeSessionId);
      if (res?.data?.sessionInfo) {
        setSessionInfo(res.data.sessionInfo);
      }
      setSessionStarted(false);
      setSessionStopped(true);
      setSnackbar({
        open: true,
        message: 'Session stopped. Review attendance and click "Submit Attendance" to finalize.',
      });
    } catch (err) {
      const msg = err.response?.data?.detail || err.message || 'Failed to stop session';
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, [activeSessionId, stopBrowserCamera, disconnect, setSessionInfo]);

  const handleTimeUp = useCallback(async () => {
    stopBrowserCamera();
    disconnect();
    if (activeSessionId) {
      try {
        await stopAttendance(activeSessionId);
      } catch {
        // Server lazily marks session expired on next read
      }
    }
    setSessionStarted(false);
    setSessionStopped(true);
    setSnackbar({
      open: true,
      message: 'Session timer completed! Please submit attendance to finalize.',
    });
  }, [activeSessionId, stopBrowserCamera, disconnect]);

  const handleManualMark = async (regNo) => {
    if (!subjectId) {
      setError('Select a subject before marking attendance.');
      return;
    }
    try {
      const res = await markStudentManual(regNo, subjectId, activeSessionId, 'present');
      if (res?.sessionId && !activeSessionId) {
        setLocalActiveSessionId(res.sessionId);
        setActiveSessionId(res.sessionId);
      }
      if (res?.student) {
        addRecognizedStudent(res.student);
      }
      setManualSuccess(`Marked ${regNo} present!`);
      setTimeout(() => setManualSuccess(''), 3000);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Failed to mark attendance');
    }
  };

  const handleSubmitAttendance = async () => {
    setSubmitLoading(true);
    setError('');
    try {
      const res = await submitAttendanceSession({
        sessionId: activeSessionId,
        subjectId,
        records: recognizedStudents,
        markAbsentRemaining: false,
      });
      stopBrowserCamera();
      disconnect();
      setSessionStarted(false);
      setSessionStopped(false);
      setSubmitted(true);
      setLocalActiveSessionId(null);
      setActiveSessionId(null);
      setSubmitSuccess(
        res.message || `Attendance finalized! ${res.markedCount} student(s) recorded.`
      );
      setSnackbar({
        open: true,
        message: 'Attendance successfully finalized and saved!',
      });
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Failed to submit attendance');
    } finally {
      setSubmitLoading(false);
    }
  };

  const selectedSubjectMeta = subjects.find((s) => s.subjectId === subjectId);

  return (
    <Box sx={{ pb: 4 }}>
      <Box
        sx={{
          display: 'flex',
          flexDirection: { xs: 'column', md: 'row' },
          justifyContent: 'space-between',
          alignItems: { xs: 'flex-start', md: 'center' },
          gap: 2,
          mb: 3,
          pb: 2,
          borderBottom: '1px solid #e2e8f0',
        }}
      >
        <Box>
          <Typography variant="h5" sx={{ fontWeight: 800, color: '#0f172a' }}>
            Live Attendance Session
          </Typography>
          <Typography variant="body2" sx={{ color: '#64748b', mt: 0.5 }}>
            InsightFace real-time recognition via browser webcam ({transportMode.toUpperCase()} mode).
          </Typography>
          {selectedSubjectMeta && (selectedSubjectMeta.topic || selectedSubjectMeta.classDate) && (
            <Typography variant="caption" sx={{ color: '#0369a1', fontWeight: 600, display: 'block', mt: 0.5 }}>
              {selectedSubjectMeta.topic ? `Topic: ${selectedSubjectMeta.topic}` : ''}
              {selectedSubjectMeta.topic && selectedSubjectMeta.classDate ? ' • ' : ''}
              {selectedSubjectMeta.classDate ? `${selectedSubjectMeta.classDate}` : ''}
              {selectedSubjectMeta.startTime && selectedSubjectMeta.endTime
                ? ` (${selectedSubjectMeta.startTime} – ${selectedSubjectMeta.endTime})`
                : ''}
            </Typography>
          )}
        </Box>

        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, flexWrap: 'wrap' }}>
          <FormControl size="small" sx={{ minWidth: 220 }}>
            <InputLabel>Select Course</InputLabel>
            <Select
              value={subjectId}
              label="Select Course"
              disabled={sessionStarted}
              onChange={(e) => setSubjectId(e.target.value)}
              sx={{ bgcolor: '#ffffff' }}
            >
              {subjects.map((sub) => (
                <MenuItem key={sub.subjectId} value={sub.subjectId}>
                  {sub.code || sub.subjectId} — {sub.subjectName}
                </MenuItem>
              ))}
              {subjects.length === 0 && (
                <MenuItem disabled value="">
                  No assigned subjects found
                </MenuItem>
              )}
            </Select>
          </FormControl>

          {!sessionStarted ? (
            <Button
              id="start-session-btn"
              variant="contained"
              size="medium"
              startIcon={<PlayIcon />}
              onClick={handleStart}
              disabled={loading || !subjectId}
              sx={{
                bgcolor: '#0284c7',
                '&:hover': { bgcolor: '#0369a1' },
                fontWeight: 700,
              }}
            >
              Start Session
            </Button>
          ) : (
            <Button
              id="stop-session-btn"
              variant="contained"
              size="medium"
              startIcon={<StopIcon />}
              onClick={handleStop}
              disabled={loading}
              sx={{
                bgcolor: '#ef4444',
                '&:hover': { bgcolor: '#dc2626' },
                fontWeight: 700,
              }}
            >
              Stop Session
            </Button>
          )}

          {(sessionStopped || recognizedStudents.length > 0) && !submitted && (
            <Button
              id="submit-attendance-btn"
              variant="contained"
              size="medium"
              color="success"
              startIcon={
                submitLoading ? <CircularProgress size={18} sx={{ color: '#fff' }} /> : <SubmitIcon />
              }
              onClick={handleSubmitAttendance}
              disabled={submitLoading || !subjectId}
              sx={{
                bgcolor: '#10b981',
                '&:hover': { bgcolor: '#059669' },
                fontWeight: 700,
              }}
            >
              {submitLoading ? 'Submitting...' : 'Submit Attendance'}
            </Button>
          )}

          <Button
            variant="outlined"
            size="medium"
            startIcon={<DownloadIcon />}
            onClick={() => exportAttendanceCSV(subjectId ? { subjectId } : {})}
            sx={{
              borderColor: '#cbd5e1',
              color: '#475569',
              '&:hover': { borderColor: '#0284c7', color: '#0284c7' },
            }}
          >
            Export CSV
          </Button>
        </Box>
      </Box>

      {submitted && (
        <Alert
          severity="success"
          icon={<CheckIcon fontSize="inherit" />}
          sx={{ mb: 3, borderRadius: 2 }}
          action={
            <Box sx={{ display: 'flex', gap: 1 }}>
              <Button
                color="inherit"
                size="small"
                startIcon={<HistoryIcon />}
                onClick={() => navigate('/teacher/history')}
              >
                View History
              </Button>
              <Button
                color="inherit"
                size="small"
                startIcon={<BackIcon />}
                onClick={() => navigate('/teacher')}
              >
                Dashboard
              </Button>
            </Box>
          }
        >
          {submitSuccess}
        </Alert>
      )}

      {sessionStopped && !submitted && (
        <Alert
          severity="info"
          sx={{ mb: 3, borderRadius: 2 }}
          action={
            <Button
              color="inherit"
              size="small"
              variant="contained"
              startIcon={<SubmitIcon />}
              onClick={handleSubmitAttendance}
              disabled={submitLoading}
              sx={{ bgcolor: '#0284c7', color: '#fff', '&:hover': { bgcolor: '#0369a1' } }}
            >
              Submit Attendance Now
            </Button>
          }
        >
          Session stopped. <strong>{recognizedStudents.length} student(s)</strong> marked present. Click "Submit Attendance Now" to finalize.
        </Alert>
      )}

      {cameraError && (
        <Alert severity="warning" sx={{ mb: 3, borderRadius: 2 }}>
          {cameraError}
        </Alert>
      )}

      {error && (
        <Alert severity="error" onClose={() => setError('')} sx={{ mb: 3, borderRadius: 2 }}>
          {error}
        </Alert>
      )}

      {manualSuccess && (
        <Alert severity="success" onClose={() => setManualSuccess('')} sx={{ mb: 3, borderRadius: 2 }}>
          {manualSuccess}
        </Alert>
      )}

      <Grid container spacing={3}>
        <Grid item xs={12} md={8}>
          <Card sx={{ height: '100%', border: '1px solid #e0f2fe', bgcolor: '#ffffff' }}>
            <CardContent sx={{ p: 2.5 }}>
              <LiveFeed
                frame={currentFrame}
                faces={detectedFaces}
                frameSize={frameSize}
                framesScanned={framesScanned}
                isActive={sessionStarted}
                localVideoRef={localVideoRef}
                cameraError={cameraError}
              />
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={4}>
          <Card sx={{ mb: 2.5, border: '1px solid #e0f2fe', bgcolor: '#ffffff' }}>
            <CardContent sx={{ p: 2.5 }}>
              <CountdownTimer
                endTime={sessionInfo?.endTime}
                durationMinutes={sessionInfo?.durationMinutes || 5}
                isActive={sessionStarted}
                onTimeUp={handleTimeUp}
              />
            </CardContent>
          </Card>

          <Card sx={{ mb: 2.5, border: '1px solid #e0f2fe', bgcolor: '#ffffff' }}>
            <CardContent sx={{ p: 2.5 }}>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 1.5 }}>
                <Typography variant="subtitle2" sx={{ fontWeight: 700, color: '#0f172a' }}>
                  Student Roster (Manual Mark)
                </Typography>
                <Chip
                  label={`${recognizedStudents.length}/${registeredStudents.length} Present`}
                  size="small"
                  sx={{ bgcolor: '#ecfdf5', color: '#059669', fontWeight: 700 }}
                />
              </Box>

              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1, maxHeight: 220, overflowY: 'auto' }}>
                {registeredStudents.map((s) => {
                  const isMarked = recognizedStudents.some((r) => r.registrationNumber === s.reg);
                  return (
                    <Box
                      key={s.reg}
                      sx={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        p: 1.2,
                        borderRadius: 1.5,
                        bgcolor: '#f8fafc',
                        border: '1px solid #e2e8f0',
                      }}
                    >
                      <Box>
                        <Typography variant="body2" sx={{ fontWeight: 600, color: '#0f172a' }}>
                          {s.name}
                        </Typography>
                        <Typography variant="caption" sx={{ color: '#64748b' }}>
                          ID: {s.reg}
                        </Typography>
                      </Box>

                      {isMarked ? (
                        <Chip
                          icon={<CheckIcon />}
                          label="Marked"
                          size="small"
                          color="success"
                          sx={{ fontWeight: 700 }}
                        />
                      ) : (
                        <Button
                          size="small"
                          variant="outlined"
                          disabled={submitted}
                          onClick={() => handleManualMark(s.reg)}
                          sx={{
                            fontSize: '0.75rem',
                            py: 0.5,
                            px: 1.2,
                            borderColor: '#0284c7',
                            color: '#0284c7',
                            bgcolor: '#f0f9ff',
                            textTransform: 'none',
                            fontWeight: 600,
                            '&:hover': { borderColor: '#0369a1', bgcolor: '#e0f2fe' },
                          }}
                        >
                          Mark Present
                        </Button>
                      )}
                    </Box>
                  );
                })}
                {registeredStudents.length === 0 && (
                  <Typography variant="caption" sx={{ color: '#94a3b8', textAlign: 'center', py: 2 }}>
                    No registered students found.
                  </Typography>
                )}
              </Box>
            </CardContent>
          </Card>

          <Card sx={{ border: '1px solid #e0f2fe', bgcolor: '#ffffff' }}>
            <CardContent sx={{ p: 2.5 }}>
              <RecognizedList students={recognizedStudents} />
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      <Snackbar
        open={snackbar.open}
        autoHideDuration={4000}
        onClose={() => setSnackbar({ ...snackbar, open: false })}
        message={snackbar.message}
      />
    </Box>
  );
}
