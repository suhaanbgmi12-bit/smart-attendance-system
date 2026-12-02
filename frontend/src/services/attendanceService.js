import api from './api';

/**
 * Start an attendance session for a subject.
 */
export const startAttendance = async (subjectId, durationMinutes = null) => {
  const payload = durationMinutes ? { subjectId, durationMinutes } : { subjectId };
  const response = await api.post('/attendance/start', payload);
  return response.data;
};

/**
 * Stop an active attendance session.
 */
export const stopAttendance = async (sessionId = null) => {
  const payload = sessionId ? { sessionId } : {};
  const response = await api.post('/attendance/stop', payload);
  return response.data;
};

/**
 * Stateless HTTP frame recognition endpoint (AWS Lambda & API Gateway compatible).
 */
export const recognizeFrame = async (sessionId, jpegBlob, includeAnnotated = false) => {
  const formData = new FormData();
  formData.append('file', jpegBlob, 'frame.jpg');
  if (sessionId) {
    formData.append('sessionId', sessionId);
  }
  formData.append('includeAnnotated', String(includeAnnotated));

  const response = await api.post('/attendance/recognize-frame', formData);
  return response.data;
};

/**
 * Get the current session status.
 */
export const getSessionStatus = async (sessionId = null) => {
  const params = sessionId ? { sessionId } : {};
  const response = await api.get('/attendance/status', { params });
  return response.data;
};

/**
 * Get attendance history with optional filters.
 */
export const getAttendanceHistory = async (params = {}) => {
  const response = await api.get('/attendance/history', { params });
  return response.data;
};

/**
 * Get attendance stats for a student.
 */
export const getStudentStats = async (studentId) => {
  const response = await api.get(`/attendance/stats/${studentId}`);
  return response.data;
};

/**
 * Manually mark a student's attendance in the current/unfinalized session.
 */
export const markStudentManual = async (
  registrationNumber,
  subjectId,
  sessionId = null,
  status = 'present'
) => {
  const response = await api.post('/attendance/mark-manual', {
    registrationNumber,
    subjectId,
    sessionId,
    status,
  });
  return response.data;
};

/**
 * Export attendance as CSV (returns blob download).
 */
export const exportAttendanceCSV = async (params = {}) => {
  const response = await api.get('/attendance/export', {
    params,
    responseType: 'blob',
  });
  const url = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', `attendance_${params.date || 'all'}.csv`);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
};

/**
 * Idempotently finalize and commit an attendance session on the backend.
 */
export const submitAttendanceSession = async (data) => {
  const response = await api.post('/attendance/session/submit', data);
  return response.data;
};

/**
 * Get professor assigned and completed classes stats.
 */
export const getProfessorStats = async (teacherId) => {
  const response = await api.get(`/attendance/professor-stats/${teacherId}`);
  return response.data;
};
