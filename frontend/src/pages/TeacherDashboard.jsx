import { useState, useEffect, useMemo } from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Grid,
  Button,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Alert,
  TextField,
  Chip,
  IconButton,
  Divider,
} from '@mui/material';
import {
  PlayArrow as PlayIcon,
  Today as TodayIcon,
  AssignmentTurnedIn as CompletedIcon,
  MenuBook as BookIcon,
  HourglassEmpty as RemainingIcon,
  AddCircleOutline as AddIcon,
  CalendarMonth as CalendarIcon,
  AccessTime as TimeIcon,
  DeleteOutline as DeleteIcon,
  Topic as TopicIcon,
} from '@mui/icons-material';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { getSubjects, createSubject, deleteSubject } from '../services/studentService';
import { getAttendanceHistory, getProfessorStats } from '../services/attendanceService';

function getDefaultClassSchedule() {
  const now = new Date();
  const dateStr = now.toLocaleDateString('en-CA');
  const startHour = Math.min(now.getHours(), 22);
  const startStr = `${String(startHour).padStart(2, '0')}:00`;
  const endStr = `${String(startHour + 1).padStart(2, '0')}:00`;
  return { dateStr, startStr, endStr };
}

function addOneHour(timeStr) {
  if (!timeStr || !timeStr.includes(':')) return '';
  const [h, m] = timeStr.split(':').map(Number);
  if (Number.isNaN(h) || Number.isNaN(m)) return '';
  const totalMins = Math.min(h * 60 + m + 60, 23 * 60 + 59);
  const nh = Math.floor(totalMins / 60);
  const nm = totalMins % 60;
  return `${String(nh).padStart(2, '0')}:${String(nm).padStart(2, '0')}`;
}

function computeDurationMinutes(startStr, endStr) {
  if (!startStr || !endStr || !startStr.includes(':') || !endStr.includes(':')) return null;
  const [sh, sm] = startStr.split(':').map(Number);
  const [eh, em] = endStr.split(':').map(Number);
  if ([sh, sm, eh, em].some(Number.isNaN)) return null;
  return eh * 60 + em - (sh * 60 + sm);
}

function StatCard({ title, value, icon, color = '#0284c7', bgColor = '#f0f9ff' }) {
  return (
    <Card
      sx={{
        height: '100%',
        bgcolor: '#ffffff',
        border: '1px solid #e2e8f0',
        boxShadow: '0 1px 3px rgba(0,0,0,0.05)',
      }}
    >
      <CardContent sx={{ p: 3 }}>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <Box>
            <Typography variant="body2" sx={{ color: '#64748b', fontWeight: 600, mb: 0.5 }}>
              {title}
            </Typography>
            <Typography variant="h3" sx={{ fontWeight: 800, color: '#0f172a' }}>
              {value}
            </Typography>
          </Box>
          <Box
            sx={{
              p: 1.5,
              borderRadius: 2,
              bgcolor: bgColor,
              color,
              display: 'flex',
              alignItems: 'center',
            }}
          >
            {icon}
          </Box>
        </Box>
      </CardContent>
    </Card>
  );
}

export default function TeacherDashboard() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const defaults = useMemo(() => getDefaultClassSchedule(), []);

  const [subjects, setSubjects] = useState([]);
  const [selectedSubject, setSelectedSubject] = useState('');
  const [todayCount, setTodayCount] = useState(0);
  const [profStats, setProfStats] = useState({
    assignedClasses: 20,
    completedClasses: 0,
    remainingClasses: 20,
  });
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Create New Class Form state
  const [newSubjectName, setNewSubjectName] = useState('');
  const [newClassTopic, setNewClassTopic] = useState('');
  const [classDate, setClassDate] = useState(defaults.dateStr);
  const [startTime, setStartTime] = useState(defaults.startStr);
  const [endTime, setEndTime] = useState(defaults.endStr);
  const [endTimeTouched, setEndTimeTouched] = useState(false);
  const [creatingClass, setCreatingClass] = useState(false);

  const durationMinutes = computeDurationMinutes(startTime, endTime);
  const isTimeRangeValid = durationMinutes !== null && durationMinutes > 0;

  useEffect(() => {
    if (!user) return;
    const teacherId = user.registrationNumber || user.uid;

    async function loadData() {
      try {
        const subjectRes = await getSubjects(teacherId);
        const loadedSubjects = subjectRes.subjects || [];
        setSubjects(loadedSubjects);
        if (loadedSubjects.length > 0) {
          setSelectedSubject((prev) => prev || loadedSubjects[0].subjectId);
        }

        const today = new Date().toLocaleDateString('en-CA');
        const historyRes = await getAttendanceHistory({ date: today });
        setTodayCount(historyRes.total || 0);

        const statsRes = await getProfessorStats(teacherId);
        if (statsRes?.stats) {
          setProfStats(statsRes.stats);
        }
      } catch (err) {
        setError(err.response?.data?.detail || 'Failed to load dashboard data.');
      }
    }

    loadData();
  }, [user]);

  const handleStartTimeChange = (value) => {
    setStartTime(value);
    if (!endTimeTouched) {
      const nextEnd = addOneHour(value);
      if (nextEnd) setEndTime(nextEnd);
    }
  };

  const handleCreateClass = async (e) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');

    if (!newSubjectName.trim()) {
      setError('Please enter a subject name.');
      return;
    }
    if (!isTimeRangeValid) {
      setError('Class end time must be after start time.');
      return;
    }

    setCreatingClass(true);
    try {
      const res = await createSubject({
        subjectName: newSubjectName.trim(),
        topic: newClassTopic.trim(),
        classDate,
        startTime,
        endTime,
      });

      const created = res.subject;
      if (created) {
        setSubjects((prev) => [created, ...prev]);
        setSelectedSubject(created.subjectId);
      }

      setSuccessMsg(
        `Class "${created?.subjectName || newSubjectName}" scheduled for ${classDate} (${startTime} – ${endTime}).`
      );
      setNewSubjectName('');
      setNewClassTopic('');
      setEndTimeTouched(false);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create class.');
    } finally {
      setCreatingClass(false);
    }
  };

  const handleDeleteClass = async (subjectId) => {
    try {
      await deleteSubject(subjectId);
      setSubjects((prev) => {
        const next = prev.filter((s) => s.subjectId !== subjectId);
        if (selectedSubject === subjectId) {
          setSelectedSubject(next[0]?.subjectId || '');
        }
        return next;
      });
      setSuccessMsg(`Removed class ${subjectId}.`);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to delete class.');
    }
  };

  const handleStartAttendance = () => {
    if (!selectedSubject) {
      setError('Please select a subject first.');
      return;
    }
    navigate('/teacher/attendance', { state: { subjectId: selectedSubject } });
  };

  return (
    <Box>
      <Box sx={{ mb: 4, pb: 2, borderBottom: '1px solid #e2e8f0' }}>
        <Typography variant="h5" sx={{ fontWeight: 800, color: '#0f172a', mb: 0.5 }}>
          Faculty Dashboard
        </Typography>
        <Typography variant="body2" sx={{ color: '#64748b' }}>
          Welcome back, <strong>{user?.name || 'Professor'}</strong> (ID: {user?.registrationNumber || user?.uid})!
        </Typography>
      </Box>

      {error && (
        <Alert severity="warning" onClose={() => setError('')} sx={{ mb: 3, borderRadius: 2 }}>
          {error}
        </Alert>
      )}
      {successMsg && (
        <Alert severity="success" onClose={() => setSuccessMsg('')} sx={{ mb: 3, borderRadius: 2 }}>
          {successMsg}
        </Alert>
      )}

      <Grid container spacing={3} sx={{ mb: 4 }}>
        <Grid item xs={12} sm={6} md={3}>
          <StatCard
            title="Classes Assigned"
            value={profStats.assignedClasses}
            icon={<BookIcon sx={{ fontSize: 28 }} />}
            color="#0284c7"
            bgColor="#f0f9ff"
          />
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <StatCard
            title="Classes Completed"
            value={profStats.completedClasses}
            icon={<CompletedIcon sx={{ fontSize: 28 }} />}
            color="#10b981"
            bgColor="#ecfdf5"
          />
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <StatCard
            title="Classes Remaining"
            value={profStats.remainingClasses}
            icon={<RemainingIcon sx={{ fontSize: 28 }} />}
            color="#f59e0b"
            bgColor="#fffbeb"
          />
        </Grid>
        <Grid item xs={12} sm={6} md={3}>
          <StatCard
            title="Today's Attendance"
            value={todayCount}
            icon={<TodayIcon sx={{ fontSize: 28 }} />}
            color="#0ea5e9"
            bgColor="#e0f2fe"
          />
        </Grid>
      </Grid>

      <Grid container spacing={3} sx={{ mb: 4 }}>
        {/* Create New Class Form */}
        <Grid item xs={12} lg={6}>
          <Card sx={{ height: '100%', border: '1px solid #e2e8f0', bgcolor: '#ffffff' }}>
            <CardContent sx={{ p: 3.5 }}>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 0.5 }}>
                <AddIcon sx={{ color: '#0284c7' }} />
                <Typography variant="h6" sx={{ fontWeight: 700, color: '#0f172a' }}>
                  Create New Class
                </Typography>
              </Box>
              <Typography variant="body2" sx={{ color: '#64748b', mb: 2.5 }}>
                Schedule a new class session with subject, lesson topic, date, and time window.
              </Typography>

              <Box component="form" onSubmit={handleCreateClass} sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                <TextField
                  id="class-subject-name"
                  label="Subject Name"
                  placeholder="e.g. Computer Networks & IoT"
                  value={newSubjectName}
                  onChange={(e) => setNewSubjectName(e.target.value)}
                  fullWidth
                  required
                />

                <TextField
                  id="class-topic-input"
                  label="Topic to be Taught"
                  placeholder="e.g. MQTT Protocol & Sensor Interfacing"
                  value={newClassTopic}
                  onChange={(e) => setNewClassTopic(e.target.value)}
                  fullWidth
                  multiline
                  minRows={2}
                />

                <Grid container spacing={2}>
                  <Grid item xs={12} sm={4}>
                    <TextField
                      id="class-date-picker"
                      label="Class Date"
                      type="date"
                      value={classDate}
                      onChange={(e) => setClassDate(e.target.value)}
                      InputLabelProps={{ shrink: true }}
                      fullWidth
                      required
                    />
                  </Grid>
                  <Grid item xs={6} sm={4}>
                    <TextField
                      id="class-start-time"
                      label="Start Time"
                      type="time"
                      value={startTime}
                      onChange={(e) => handleStartTimeChange(e.target.value)}
                      InputLabelProps={{ shrink: true }}
                      fullWidth
                      required
                    />
                  </Grid>
                  <Grid item xs={6} sm={4}>
                    <TextField
                      id="class-end-time"
                      label="End Time"
                      type="time"
                      value={endTime}
                      onChange={(e) => {
                        setEndTime(e.target.value);
                        setEndTimeTouched(true);
                      }}
                      InputLabelProps={{ shrink: true }}
                      error={!isTimeRangeValid}
                      fullWidth
                      required
                    />
                  </Grid>
                </Grid>

                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mt: 0.5 }}>
                  <Chip
                    icon={<TimeIcon sx={{ fontSize: 16 }} />}
                    label={
                      isTimeRangeValid
                        ? `Duration: ${durationMinutes} min${durationMinutes === 60 ? ' (1 hr)' : ''}`
                        : 'End time must be after start time'
                    }
                    size="small"
                    color={isTimeRangeValid ? 'primary' : 'error'}
                    variant="outlined"
                  />
                  <Button
                    id="create-class-btn"
                    type="submit"
                    variant="contained"
                    startIcon={<AddIcon />}
                    disabled={creatingClass || !newSubjectName.trim() || !isTimeRangeValid}
                    sx={{
                      px: 3,
                      py: 1.1,
                      bgcolor: '#0284c7',
                      fontWeight: 700,
                      '&:hover': { bgcolor: '#0369a1' },
                    }}
                  >
                    {creatingClass ? 'Creating...' : 'Create Class'}
                  </Button>
                </Box>
              </Box>
            </CardContent>
          </Card>
        </Grid>

        {/* Start Live Attendance Session + My Classes */}
        <Grid item xs={12} lg={6}>
          <Card sx={{ height: '100%', border: '1px solid #e0f2fe', bgcolor: '#ffffff' }}>
            <CardContent sx={{ p: 3.5 }}>
              <Typography variant="h6" sx={{ fontWeight: 700, mb: 0.5, color: '#0f172a' }}>
                Start Live Attendance Session
              </Typography>
              <Typography variant="body2" sx={{ color: '#64748b', mb: 2.5 }}>
                Select a class to launch the AI camera stream, review recognized students, and finalize attendance.
              </Typography>

              <Grid container spacing={2} alignItems="center" sx={{ mb: 3 }}>
                <Grid item xs={12} sm={7}>
                  <FormControl fullWidth size="medium">
                    <InputLabel id="subject-select-label">Select Course / Class</InputLabel>
                    <Select
                      labelId="subject-select-label"
                      id="subject-select"
                      value={selectedSubject}
                      onChange={(e) => {
                        setSelectedSubject(e.target.value);
                        setError('');
                      }}
                      label="Select Course / Class"
                      sx={{ bgcolor: '#ffffff' }}
                    >
                      {subjects.map((sub) => (
                        <MenuItem key={sub.subjectId} value={sub.subjectId}>
                          <strong>{sub.code || sub.subjectId}</strong> — {sub.subjectName}
                          {sub.topic ? ` (${sub.topic})` : ''}
                        </MenuItem>
                      ))}
                      {subjects.length === 0 && (
                        <MenuItem disabled>No classes created yet.</MenuItem>
                      )}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12} sm={5}>
                  <Button
                    id="start-attendance-btn"
                    variant="contained"
                    size="large"
                    fullWidth
                    disabled={!selectedSubject}
                    startIcon={<PlayIcon />}
                    onClick={handleStartAttendance}
                    sx={{
                      py: 1.7,
                      bgcolor: '#0284c7',
                      fontSize: '0.95rem',
                      fontWeight: 700,
                      '&:hover': { bgcolor: '#0369a1' },
                    }}
                  >
                    Launch Session
                  </Button>
                </Grid>
              </Grid>

              <Divider sx={{ mb: 2 }} />

              <Typography variant="subtitle2" sx={{ fontWeight: 700, color: '#334155', mb: 1.5 }}>
                My Classes ({subjects.length})
              </Typography>

              <Box sx={{ maxHeight: 260, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 1.25, pr: 0.5 }}>
                {subjects.map((sub) => (
                  <Box
                    key={sub.subjectId}
                    sx={{
                      p: 1.5,
                      borderRadius: 2,
                      border: selectedSubject === sub.subjectId ? '1.5px solid #0284c7' : '1px solid #e2e8f0',
                      bgcolor: selectedSubject === sub.subjectId ? '#f0f9ff' : '#f8fafc',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'flex-start',
                      gap: 1,
                    }}
                  >
                    <Box sx={{ minWidth: 0 }}>
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
                        <Typography variant="subtitle2" sx={{ fontWeight: 700, color: '#0f172a' }}>
                          {sub.subjectName}
                        </Typography>
                        <Chip label={sub.code || sub.subjectId} size="small" sx={{ height: 20, fontSize: '0.7rem', fontWeight: 700 }} />
                      </Box>
                      {sub.topic && (
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mt: 0.4 }}>
                          <TopicIcon sx={{ fontSize: 14, color: '#64748b' }} />
                          <Typography variant="caption" sx={{ color: '#475569' }}>
                            {sub.topic}
                          </Typography>
                        </Box>
                      )}
                      {(sub.classDate || sub.startTime) && (
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, mt: 0.5, flexWrap: 'wrap' }}>
                          {sub.classDate && (
                            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.4 }}>
                              <CalendarIcon sx={{ fontSize: 13, color: '#0284c7' }} />
                              <Typography variant="caption" sx={{ color: '#334155', fontWeight: 600 }}>
                                {sub.classDate}
                              </Typography>
                            </Box>
                          )}
                          {sub.startTime && sub.endTime && (
                            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.4 }}>
                              <TimeIcon sx={{ fontSize: 13, color: '#0284c7' }} />
                              <Typography variant="caption" sx={{ color: '#334155', fontWeight: 600 }}>
                                {sub.startTime} – {sub.endTime}
                                {sub.durationMinutes ? ` (${sub.durationMinutes} min)` : ''}
                              </Typography>
                            </Box>
                          )}
                        </Box>
                      )}
                    </Box>

                    <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, flexShrink: 0 }}>
                      <Button
                        size="small"
                        variant="outlined"
                        startIcon={<PlayIcon sx={{ fontSize: 16 }} />}
                        onClick={() => navigate('/teacher/attendance', { state: { subjectId: sub.subjectId } })}
                        sx={{ textTransform: 'none', fontWeight: 600, py: 0.3 }}
                      >
                        Attend
                      </Button>
                      <IconButton
                        size="small"
                        color="error"
                        aria-label={`Delete ${sub.subjectName}`}
                        onClick={() => handleDeleteClass(sub.subjectId)}
                      >
                        <DeleteIcon fontSize="small" />
                      </IconButton>
                    </Box>
                  </Box>
                ))}
                {subjects.length === 0 && (
                  <Typography variant="body2" sx={{ color: '#94a3b8', py: 2, textAlign: 'center' }}>
                    No classes yet. Use "Create New Class" on the left to add one.
                  </Typography>
                )}
              </Box>
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
