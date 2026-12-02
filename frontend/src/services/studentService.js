import api from './api';

/**
 * Get all students.
 */
export const getStudents = async () => {
  const response = await api.get('/students/');
  return response.data;
};

/**
 * Get a single student.
 */
export const getStudent = async (registrationNumber) => {
  const response = await api.get(`/students/${registrationNumber}`);
  return response.data;
};

/**
 * Get all subjects.
 */
export const getSubjects = async (teacherId) => {
  const params = teacherId ? { teacherId } : {};
  const response = await api.get('/subjects/', { params });
  return response.data;
};

/**
 * Create a new subject.
 */
export const createSubject = async (subjectData) => {
  const response = await api.post('/subjects/', subjectData);
  return response.data;
};

/**
 * Delete a subject/class.
 */
export const deleteSubject = async (subjectId) => {
  const response = await api.delete(`/subjects/${subjectId}`);
  return response.data;
};
