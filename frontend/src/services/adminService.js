import api from './api';

export const getAdminUsers = async () => {
  const res = await api.get('/admin/users');
  return res.data;
};

export const addStudent = async (formData) => {
  const res = await api.post('/admin/add-student', formData);
  return res.data;
};

export const uploadStudentPhotos = async (regNo, formData) => {
  const res = await api.post(`/admin/student/${regNo}/photos`, formData);
  return res.data;
};

export const addProfessor = async (formData) => {
  const res = await api.post('/admin/add-professor', formData);
  return res.data;
};

export const deleteStudent = async (regNo) => {
  const res = await api.delete(`/admin/student/${regNo}`);
  return res.data;
};

export const deleteProfessor = async (regNo) => {
  const res = await api.delete(`/admin/professor/${regNo}`);
  return res.data;
};

export const deleteSubjectAdmin = async (subjectId) => {
  const res = await api.delete(`/subjects/${subjectId}`);
  return res.data;
};
