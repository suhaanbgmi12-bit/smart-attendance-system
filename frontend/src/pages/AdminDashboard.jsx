import { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Grid,
  TextField,
  Button,
  Tabs,
  Tab,
  Alert,
  CircularProgress,
  Table,
  TableHead,
  TableRow,
  TableCell,
  TableBody,
  TableContainer,
  Paper,
  Chip,
  IconButton,
  Tooltip,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
} from '@mui/material';
import {
  PersonAdd as StudentAddIcon,
  SupervisorAccount as ProfessorAddIcon,
  CloudUpload as UploadIcon,
  Delete as DeleteIcon,
  AdminPanelSettings as AdminIcon,
  Logout as LogoutIcon,
  School as SchoolIcon,
  Badge as BadgeIcon,
  FaceRetouchingNatural as FaceIcon,
  MenuBook as SubjectIcon,
  AddAPhoto as PhotoTrainIcon,
} from '@mui/icons-material';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
} from '@mui/material';
import { useNavigate } from 'react-router-dom';
import { logoutUser } from '../services/authService';
import {
  getAdminUsers,
  addStudent,
  addProfessor,
  deleteStudent,
  deleteProfessor,
  deleteSubjectAdmin,
  uploadStudentPhotos,
} from '../services/adminService';
import { createSubject } from '../services/studentService';

export default function AdminDashboard() {
  const navigate = useNavigate();
  const [currentTab, setCurrentTab] = useState(0);
  const [loading, setLoading] = useState(false);
  const [successMessage, setSuccessMessage] = useState('');
  const [errorMessage, setErrorMessage] = useState('');

  const [studentsList, setStudentsList] = useState([]);
  const [professorsList, setProfessorsList] = useState([]);
  const [subjectsList, setSubjectsList] = useState([]);

  // Student Form
  const [studentName, setStudentName] = useState('');
  const [studentRegNo, setStudentRegNo] = useState('');
  const [studentPassword, setStudentPassword] = useState('');
  const [studentBranch, setStudentBranch] = useState('IoT & Automation');
  const [studentSemester, setStudentSemester] = useState('5th');
  const [selectedPhotos, setSelectedPhotos] = useState([]);
  const [photoPreviews, setPhotoPreviews] = useState([]);

  // Professor Form
  const [profName, setProfName] = useState('');
  const [profRegNo, setProfRegNo] = useState('');
  const [profPassword, setProfPassword] = useState('');
  const [profDept, setProfDept] = useState('IoT & Computer Science');

  // Subject Form
  const [subjectCode, setSubjectCode] = useState('');
  const [subjectName, setSubjectName] = useState('');
  const [subjectTeacherId, setSubjectTeacherId] = useState('');

  // Retrain Photos Dialog State
  const [retrainTarget, setRetrainTarget] = useState(null);
  const [retrainPhotos, setRetrainPhotos] = useState([]);
  const [retrainPreviews, setRetrainPreviews] = useState([]);

  useEffect(() => {
    loadRoster();
  }, []);

  const loadRoster = async () => {
    try {
      const data = await getAdminUsers();
      setStudentsList(data.students || []);
      setProfessorsList(data.professors || []);
      setSubjectsList(data.subjects || []);
      if ((data.professors || []).length > 0 && !subjectTeacherId) {
        setSubjectTeacherId(data.professors[0].registrationNumber);
      }
    } catch (err) {
      setErrorMessage(err.response?.data?.detail || 'Failed to load user directory.');
    }
  };

  const handlePhotoSelect = (e) => {
    const files = Array.from(e.target.files || []);
    setSelectedPhotos(files);
    setPhotoPreviews(files.map((file) => URL.createObjectURL(file)));
  };

  const handleAddStudent = async (e) => {
    e.preventDefault();
    setErrorMessage('');
    setSuccessMessage('');

    const cleanReg = studentRegNo.trim();
    if (cleanReg.length !== 7 && cleanReg.length !== 8) {
      setErrorMessage('Student Registration Number must be 7 or 8 alphanumeric characters.');
      return;
    }
    if (studentPassword.trim().length < 6) {
      setErrorMessage('Password must be at least 6 characters long.');
      return;
    }

    setLoading(true);
    try {
      const formData = new FormData();
      formData.append('name', studentName.trim());
      formData.append('registrationNumber', cleanReg);
      formData.append('password', studentPassword.trim());
      formData.append('branch', studentBranch.trim());
      formData.append('semester', studentSemester.trim());

      for (const photo of selectedPhotos) {
        formData.append('photos', photo);
      }

      const res = await addStudent(formData);
      setSuccessMessage(res.message || 'Student registered successfully!');

      setStudentName('');
      setStudentRegNo('');
      setStudentPassword('');
      setSelectedPhotos([]);
      setPhotoPreviews([]);
      await loadRoster();
    } catch (err) {
      setErrorMessage(err.response?.data?.detail || err.message || 'Failed to register student');
    } finally {
      setLoading(false);
    }
  };

  const handleAddProfessor = async (e) => {
    e.preventDefault();
    setErrorMessage('');
    setSuccessMessage('');

    const cleanReg = profRegNo.trim();
    if (cleanReg.length !== 5) {
      setErrorMessage('Professor ID must be exactly 5 alphanumeric characters.');
      return;
    }
    if (profPassword.trim().length < 6) {
      setErrorMessage('Password must be at least 6 characters long.');
      return;
    }

    setLoading(true);
    try {
      const formData = new FormData();
      formData.append('name', profName.trim());
      formData.append('registrationNumber', cleanReg);
      formData.append('password', profPassword.trim());
      formData.append('department', profDept.trim());

      const res = await addProfessor(formData);
      setSuccessMessage(res.message || 'Professor registered successfully!');
      setProfName('');
      setProfRegNo('');
      setProfPassword('');
      await loadRoster();
    } catch (err) {
      setErrorMessage(err.response?.data?.detail || err.message || 'Failed to register professor');
    } finally {
      setLoading(false);
    }
  };

  const handleAddSubject = async (e) => {
    e.preventDefault();
    setErrorMessage('');
    setSuccessMessage('');
    setLoading(true);
    try {
      const res = await createSubject({
        subjectId: subjectCode.trim().toUpperCase(),
        subjectName: subjectName.trim(),
        teacherId: subjectTeacherId.trim(),
      });
      setSuccessMessage(res.message || 'Subject created successfully!');
      setSubjectCode('');
      setSubjectName('');
      await loadRoster();
    } catch (err) {
      setErrorMessage(err.response?.data?.detail || err.message || 'Failed to create subject');
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteStudent = async (regNo) => {
    if (!window.confirm(`Delete Student ${regNo}?`)) return;
    try {
      await deleteStudent(regNo);
      setSuccessMessage(`Student ${regNo} deleted successfully.`);
      await loadRoster();
    } catch (err) {
      setErrorMessage(err.response?.data?.detail || err.message || 'Failed to delete student');
    }
  };

  const handleDeleteProfessor = async (regNo) => {
    if (!window.confirm(`Delete Professor ${regNo}?`)) return;
    try {
      await deleteProfessor(regNo);
      setSuccessMessage(`Professor ${regNo} deleted successfully.`);
      await loadRoster();
    } catch (err) {
      setErrorMessage(err.response?.data?.detail || err.message || 'Failed to delete professor');
    }
  };

  const handleDeleteSubject = async (sid) => {
    if (!window.confirm(`Delete Subject ${sid}?`)) return;
    try {
      await deleteSubjectAdmin(sid);
      setSuccessMessage(`Subject ${sid} deleted successfully.`);
      await loadRoster();
    } catch (err) {
      setErrorMessage(err.response?.data?.detail || err.message || 'Failed to delete subject');
    }
  };

  const handleLogout = async () => {
    await logoutUser();
    navigate('/login');
  };

  const handleOpenRetrain = (student) => {
    setRetrainTarget(student);
    setRetrainPhotos([]);
    setRetrainPreviews([]);
  };

  const handleRetrainSubmit = async () => {
    if (!retrainTarget || retrainPhotos.length === 0) return;
    setLoading(true);
    setErrorMessage('');
    setSuccessMessage('');
    try {
      const formData = new FormData();
      for (const file of retrainPhotos) {
        formData.append('photos', file);
      }
      const res = await uploadStudentPhotos(retrainTarget.registrationNumber, formData);
      setSuccessMessage(
        `${retrainTarget.name} (${retrainTarget.registrationNumber}): ${res.message || 'Face photos trained!'}`
      );
      setRetrainTarget(null);
      setRetrainPhotos([]);
      setRetrainPreviews([]);
      await loadRoster();
    } catch (err) {
      setErrorMessage(err.response?.data?.detail || err.message || 'Failed to train face photos.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Box sx={{ minHeight: '100vh', bgcolor: '#f8fafc', p: { xs: 2, md: 4 } }}>
      <Box
        sx={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          mb: 4,
          pb: 2,
          borderBottom: '1px solid #e2e8f0',
        }}
      >
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
          <Box
            sx={{
              p: 1.2,
              borderRadius: 2,
              bgcolor: '#e0f2fe',
              color: '#0284c7',
              display: 'flex',
              alignItems: 'center',
            }}
          >
            <AdminIcon sx={{ fontSize: 28 }} />
          </Box>
          <Box>
            <Typography variant="h5" sx={{ fontWeight: 800, color: '#0f172a' }}>
              Admin Dashboard
            </Typography>
            <Typography variant="body2" sx={{ color: '#64748b' }}>
              User Management, Subjects & Face Recognition Training
            </Typography>
          </Box>
        </Box>

        <Button
          variant="outlined"
          color="inherit"
          size="small"
          startIcon={<LogoutIcon />}
          onClick={handleLogout}
          sx={{
            borderColor: '#cbd5e1',
            color: '#475569',
            '&:hover': { borderColor: '#ef4444', color: '#ef4444' },
          }}
        >
          Logout
        </Button>
      </Box>

      <Grid container spacing={3} sx={{ mb: 4 }}>
        <Grid item xs={12} sm={4}>
          <Card sx={{ bgcolor: '#ffffff', border: '1px solid #e0f2fe' }}>
            <CardContent sx={{ p: 2.5, display: 'flex', alignItems: 'center', gap: 2 }}>
              <Box sx={{ p: 1.5, borderRadius: 2, bgcolor: '#f0f9ff', color: '#0284c7' }}>
                <SchoolIcon fontSize="large" />
              </Box>
              <Box>
                <Typography variant="caption" sx={{ color: '#64748b', fontWeight: 600 }}>
                  Total Students
                </Typography>
                <Typography variant="h4" sx={{ fontWeight: 800, color: '#0f172a' }}>
                  {studentsList.length}
                </Typography>
              </Box>
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} sm={4}>
          <Card sx={{ bgcolor: '#ffffff', border: '1px solid #e0f2fe' }}>
            <CardContent sx={{ p: 2.5, display: 'flex', alignItems: 'center', gap: 2 }}>
              <Box sx={{ p: 1.5, borderRadius: 2, bgcolor: '#ecfdf5', color: '#10b981' }}>
                <FaceIcon fontSize="large" />
              </Box>
              <Box>
                <Typography variant="caption" sx={{ color: '#64748b', fontWeight: 600 }}>
                  Face Models Trained
                </Typography>
                <Typography variant="h4" sx={{ fontWeight: 800, color: '#10b981' }}>
                  {studentsList.filter((s) => s.hasEmbedding).length}
                </Typography>
              </Box>
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} sm={4}>
          <Card sx={{ bgcolor: '#ffffff', border: '1px solid #e0f2fe' }}>
            <CardContent sx={{ p: 2.5, display: 'flex', alignItems: 'center', gap: 2 }}>
              <Box sx={{ p: 1.5, borderRadius: 2, bgcolor: '#eff6ff', color: '#3b82f6' }}>
                <ProfessorAddIcon fontSize="large" />
              </Box>
              <Box>
                <Typography variant="caption" sx={{ color: '#64748b', fontWeight: 600 }}>
                  Faculty Professors
                </Typography>
                <Typography variant="h4" sx={{ fontWeight: 800, color: '#0f172a' }}>
                  {professorsList.length}
                </Typography>
              </Box>
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      {successMessage && (
        <Alert severity="success" onClose={() => setSuccessMessage('')} sx={{ mb: 3, borderRadius: 2 }}>
          {successMessage}
        </Alert>
      )}
      {errorMessage && (
        <Alert severity="error" onClose={() => setErrorMessage('')} sx={{ mb: 3, borderRadius: 2 }}>
          {errorMessage}
        </Alert>
      )}

      <Box sx={{ borderBottom: 1, borderColor: '#e2e8f0', mb: 3 }}>
        <Tabs
          value={currentTab}
          onChange={(e, val) => {
            setCurrentTab(val);
            setSuccessMessage('');
            setErrorMessage('');
          }}
          variant="scrollable"
          scrollButtons="auto"
          sx={{
            '& .MuiTab-root': {
              textTransform: 'none',
              fontWeight: 700,
              fontSize: '0.95rem',
              color: '#64748b',
              minHeight: 48,
              '&.Mui-selected': { color: '#0284c7' },
            },
            '& .MuiTabs-indicator': {
              backgroundColor: '#0284c7',
              height: 3,
              borderRadius: '3px 3px 0 0',
            },
          }}
        >
          <Tab icon={<StudentAddIcon />} iconPosition="start" label="Add Student (7-8 chars)" />
          <Tab icon={<ProfessorAddIcon />} iconPosition="start" label="Add Professor (5 chars)" />
          <Tab icon={<SubjectIcon />} iconPosition="start" label="Subjects" />
          <Tab icon={<BadgeIcon />} iconPosition="start" label="Registered Roster" />
        </Tabs>
      </Box>

      {/* TAB 0: ADD STUDENT */}
      {currentTab === 0 && (
        <Card sx={{ maxWidth: 850, mx: 'auto', border: '1px solid #e2e8f0' }}>
          <CardContent sx={{ p: 4 }}>
            <Box sx={{ mb: 3 }}>
              <Typography variant="h6" sx={{ fontWeight: 700, color: '#0f172a' }}>
                Register New Student
              </Typography>
              <Typography variant="body2" sx={{ color: '#64748b' }}>
                Registration Number must be <strong>7 or 8 alphanumeric characters</strong>. Password requires at least 6 characters.
              </Typography>
            </Box>

            <Box component="form" onSubmit={handleAddStudent}>
              <Grid container spacing={2.5}>
                <Grid item xs={12} sm={6}>
                  <TextField
                    id="student-name"
                    label="Full Name"
                    fullWidth
                    required
                    value={studentName}
                    onChange={(e) => setStudentName(e.target.value)}
                  />
                </Grid>

                <Grid item xs={12} sm={6}>
                  <TextField
                    id="student-regno"
                    label="Registration Number (7 or 8 chars)"
                    fullWidth
                    required
                    value={studentRegNo}
                    onChange={(e) => setStudentRegNo(e.target.value.trim())}
                    placeholder="e.g. 12401883"
                    helperText={`${studentRegNo.length} characters`}
                    error={studentRegNo.length > 0 && studentRegNo.length !== 7 && studentRegNo.length !== 8}
                  />
                </Grid>

                <Grid item xs={12} sm={6}>
                  <TextField
                    id="student-password"
                    label="Initial Password (min 6 chars)"
                    type="password"
                    fullWidth
                    required
                    value={studentPassword}
                    onChange={(e) => setStudentPassword(e.target.value)}
                  />
                </Grid>

                <Grid item xs={12} sm={3}>
                  <TextField
                    label="Branch"
                    fullWidth
                    value={studentBranch}
                    onChange={(e) => setStudentBranch(e.target.value)}
                  />
                </Grid>

                <Grid item xs={12} sm={3}>
                  <TextField
                    label="Semester"
                    fullWidth
                    value={studentSemester}
                    onChange={(e) => setStudentSemester(e.target.value)}
                  />
                </Grid>

                <Grid item xs={12}>
                  <Box
                    sx={{
                      border: '2px dashed #bae6fd',
                      bgcolor: '#f0f9ff',
                      p: 3,
                      borderRadius: 3,
                      textAlign: 'center',
                    }}
                  >
                    <UploadIcon sx={{ fontSize: 40, color: '#0284c7', mb: 1 }} />
                    <Typography variant="body1" sx={{ fontWeight: 700, color: '#0369a1', mb: 0.5 }}>
                      Upload Face Photos for AI Recognition Model
                    </Typography>
                    <Typography variant="body2" sx={{ color: '#64748b', mb: 2 }}>
                      Upload 2 to 5 clear JPEG/PNG photos of the student&apos;s face.
                    </Typography>

                    <Button
                      variant="contained"
                      component="label"
                      size="small"
                      startIcon={<UploadIcon />}
                      sx={{ bgcolor: '#0284c7', '&:hover': { bgcolor: '#0369a1' } }}
                    >
                      Choose Photo Files
                      <input
                        id="student-photos-input"
                        type="file"
                        hidden
                        multiple
                        accept="image/jpeg,image/png,image/webp"
                        onChange={handlePhotoSelect}
                      />
                    </Button>

                    {selectedPhotos.length > 0 && (
                      <Box sx={{ mt: 2 }}>
                        <Typography variant="caption" sx={{ fontWeight: 700, color: '#0284c7', display: 'block', mb: 1 }}>
                          {selectedPhotos.length} photo(s) selected:
                        </Typography>
                        <Box sx={{ display: 'flex', gap: 1, justifyContent: 'center', flexWrap: 'wrap' }}>
                          {photoPreviews.map((src, idx) => (
                            <Box
                              key={idx}
                              component="img"
                              src={src}
                              alt="preview"
                              sx={{
                                width: 56,
                                height: 56,
                                objectFit: 'cover',
                                borderRadius: 2,
                                border: '2px solid #0284c7',
                              }}
                            />
                          ))}
                        </Box>
                      </Box>
                    )}
                  </Box>
                </Grid>

                <Grid item xs={12}>
                  <Button
                    id="submit-student-btn"
                    type="submit"
                    variant="contained"
                    fullWidth
                    size="large"
                    disabled={loading || (studentRegNo.length !== 7 && studentRegNo.length !== 8)}
                    sx={{ py: 1.4, bgcolor: '#0284c7', fontSize: '1rem' }}
                  >
                    {loading ? (
                      <CircularProgress size={24} sx={{ color: '#fff' }} />
                    ) : (
                      'Register Student & Train Face Model'
                    )}
                  </Button>
                </Grid>
              </Grid>
            </Box>
          </CardContent>
        </Card>
      )}

      {/* TAB 1: ADD PROFESSOR */}
      {currentTab === 1 && (
        <Card sx={{ maxWidth: 700, mx: 'auto', border: '1px solid #e2e8f0' }}>
          <CardContent sx={{ p: 4 }}>
            <Box sx={{ mb: 3 }}>
              <Typography variant="h6" sx={{ fontWeight: 700, color: '#0f172a' }}>
                Register New Professor / Faculty
              </Typography>
              <Typography variant="body2" sx={{ color: '#64748b' }}>
                Professor ID must be strictly <strong>5 alphanumeric characters</strong>. Password requires at least 6 characters.
              </Typography>
            </Box>

            <Box component="form" onSubmit={handleAddProfessor}>
              <Grid container spacing={2.5}>
                <Grid item xs={12}>
                  <TextField
                    id="prof-name"
                    label="Professor Full Name"
                    fullWidth
                    required
                    value={profName}
                    onChange={(e) => setProfName(e.target.value)}
                  />
                </Grid>

                <Grid item xs={12} sm={6}>
                  <TextField
                    id="prof-regno"
                    label="Employee / Faculty ID (5 chars)"
                    fullWidth
                    required
                    value={profRegNo}
                    onChange={(e) => setProfRegNo(e.target.value.trim())}
                    placeholder="e.g. 12345"
                    helperText={`${profRegNo.length}/5 characters`}
                    error={profRegNo.length > 0 && profRegNo.length !== 5}
                  />
                </Grid>

                <Grid item xs={12} sm={6}>
                  <TextField
                    id="prof-password"
                    label="Initial Password (min 6 chars)"
                    type="password"
                    fullWidth
                    required
                    value={profPassword}
                    onChange={(e) => setProfPassword(e.target.value)}
                  />
                </Grid>

                <Grid item xs={12}>
                  <TextField
                    label="Department"
                    fullWidth
                    value={profDept}
                    onChange={(e) => setProfDept(e.target.value)}
                  />
                </Grid>

                <Grid item xs={12}>
                  <Button
                    id="submit-prof-btn"
                    type="submit"
                    variant="contained"
                    fullWidth
                    size="large"
                    disabled={loading || profRegNo.length !== 5}
                    sx={{ py: 1.4, bgcolor: '#0284c7', fontSize: '1rem' }}
                  >
                    {loading ? <CircularProgress size={24} sx={{ color: '#fff' }} /> : 'Register Professor'}
                  </Button>
                </Grid>
              </Grid>
            </Box>
          </CardContent>
        </Card>
      )}

      {/* TAB 2: SUBJECTS */}
      {currentTab === 2 && (
        <Grid container spacing={3}>
          <Grid item xs={12} md={5}>
            <Card sx={{ border: '1px solid #e2e8f0' }}>
              <CardContent sx={{ p: 3 }}>
                <Typography variant="h6" sx={{ fontWeight: 700, mb: 2, color: '#0f172a' }}>
                  Create & Assign Subject
                </Typography>
                <Box component="form" onSubmit={handleAddSubject} sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  <TextField
                    label="Subject Code"
                    placeholder="e.g. CS302"
                    required
                    value={subjectCode}
                    onChange={(e) => setSubjectCode(e.target.value.toUpperCase())}
                  />
                  <TextField
                    label="Subject Name"
                    placeholder="e.g. Embedded IoT Systems"
                    required
                    value={subjectName}
                    onChange={(e) => setSubjectName(e.target.value)}
                  />
                  <FormControl fullWidth required>
                    <InputLabel>Assigned Professor</InputLabel>
                    <Select
                      value={subjectTeacherId}
                      label="Assigned Professor"
                      onChange={(e) => setSubjectTeacherId(e.target.value)}
                    >
                      {professorsList.map((p) => (
                        <MenuItem key={p.registrationNumber} value={p.registrationNumber}>
                          {p.name} ({p.registrationNumber})
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                  <Button
                    type="submit"
                    variant="contained"
                    disabled={loading || !subjectCode || !subjectName || !subjectTeacherId}
                  >
                    Create Subject
                  </Button>
                </Box>
              </CardContent>
            </Card>
          </Grid>

          <Grid item xs={12} md={7}>
            <TableContainer component={Paper} sx={{ border: '1px solid #e2e8f0', borderRadius: 2 }}>
              <Table>
                <TableHead sx={{ bgcolor: '#f8fafc' }}>
                  <TableRow>
                    <TableCell sx={{ fontWeight: 700 }}>Code</TableCell>
                    <TableCell sx={{ fontWeight: 700 }}>Subject Name</TableCell>
                    <TableCell sx={{ fontWeight: 700 }}>Teacher ID</TableCell>
                    <TableCell align="right" sx={{ fontWeight: 700 }}>Action</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {subjectsList.map((sub) => (
                    <TableRow key={sub.subjectId} hover>
                      <TableCell sx={{ fontWeight: 700, color: '#0284c7' }}>{sub.subjectId}</TableCell>
                      <TableCell>{sub.subjectName}</TableCell>
                      <TableCell>{sub.teacherId}</TableCell>
                      <TableCell align="right">
                        <IconButton size="small" color="error" onClick={() => handleDeleteSubject(sub.subjectId)}>
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </TableCell>
                    </TableRow>
                  ))}
                  {subjectsList.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={4} align="center" sx={{ py: 3, color: '#94a3b8' }}>
                        No subjects created yet.
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </TableContainer>
          </Grid>
        </Grid>
      )}

      {/* TAB 3: ROSTER DIRECTORY */}
      {currentTab === 3 && (
        <Box>
          <Typography variant="h6" sx={{ fontWeight: 700, mb: 2, color: '#0f172a' }}>
            Registered Students
          </Typography>
          <TableContainer component={Paper} sx={{ mb: 4, border: '1px solid #e2e8f0', borderRadius: 2 }}>
            <Table>
              <TableHead sx={{ bgcolor: '#f8fafc' }}>
                <TableRow>
                  <TableCell sx={{ fontWeight: 700, color: '#475569' }}>Reg. Number</TableCell>
                  <TableCell sx={{ fontWeight: 700, color: '#475569' }}>Name</TableCell>
                  <TableCell sx={{ fontWeight: 700, color: '#475569' }}>Branch & Sem</TableCell>
                  <TableCell sx={{ fontWeight: 700, color: '#475569' }}>Photos</TableCell>
                  <TableCell sx={{ fontWeight: 700, color: '#475569' }}>AI Face Model</TableCell>
                  <TableCell align="right" sx={{ fontWeight: 700, color: '#475569' }}>Action</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {studentsList.map((student) => (
                  <TableRow key={student.registrationNumber} hover>
                    <TableCell sx={{ fontWeight: 700, color: '#0284c7' }}>
                      {student.registrationNumber}
                    </TableCell>
                    <TableCell sx={{ fontWeight: 600 }}>{student.name}</TableCell>
                    <TableCell sx={{ color: '#64748b' }}>
                      {student.branch || 'IoT'} ({student.semester || '5th'})
                    </TableCell>
                    <TableCell>{student.photoCount || 0} photos</TableCell>
                    <TableCell>
                      <Chip
                        size="small"
                        label={student.hasEmbedding ? 'Trained' : 'Untrained'}
                        color={student.hasEmbedding ? 'success' : 'warning'}
                        variant={student.hasEmbedding ? 'filled' : 'outlined'}
                        sx={{ fontWeight: 700, fontSize: '0.75rem' }}
                      />
                    </TableCell>
                    <TableCell align="right">
                      <Tooltip title="Upload / Retrain Face Photos">
                        <IconButton
                          size="small"
                          color="primary"
                          onClick={() => handleOpenRetrain(student)}
                        >
                          <PhotoTrainIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                      <Tooltip title="Delete Student">
                        <IconButton
                          size="small"
                          color="error"
                          onClick={() => handleDeleteStudent(student.registrationNumber)}
                        >
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    </TableCell>
                  </TableRow>
                ))}
                {studentsList.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={6} align="center" sx={{ py: 3, color: '#94a3b8' }}>
                      No students registered yet.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </TableContainer>

          <Typography variant="h6" sx={{ fontWeight: 700, mb: 2, color: '#0f172a' }}>
            Registered Professors
          </Typography>
          <TableContainer component={Paper} sx={{ border: '1px solid #e2e8f0', borderRadius: 2 }}>
            <Table>
              <TableHead sx={{ bgcolor: '#f8fafc' }}>
                <TableRow>
                  <TableCell sx={{ fontWeight: 700, color: '#475569' }}>Faculty ID</TableCell>
                  <TableCell sx={{ fontWeight: 700, color: '#475569' }}>Name</TableCell>
                  <TableCell sx={{ fontWeight: 700, color: '#475569' }}>Department</TableCell>
                  <TableCell sx={{ fontWeight: 700, color: '#475569' }}>Classes</TableCell>
                  <TableCell align="right" sx={{ fontWeight: 700, color: '#475569' }}>Action</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {professorsList.map((prof) => (
                  <TableRow key={prof.registrationNumber} hover>
                    <TableCell sx={{ fontWeight: 700, color: '#0284c7' }}>
                      {prof.registrationNumber}
                    </TableCell>
                    <TableCell sx={{ fontWeight: 600 }}>{prof.name}</TableCell>
                    <TableCell sx={{ color: '#64748b' }}>{prof.department || 'IoT'}</TableCell>
                    <TableCell>
                      {prof.completedClasses || 0} / {prof.assignedClasses || 20}
                    </TableCell>
                    <TableCell align="right">
                      <Tooltip title="Delete Professor">
                        <IconButton
                          size="small"
                          color="error"
                          onClick={() => handleDeleteProfessor(prof.registrationNumber)}
                        >
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    </TableCell>
                  </TableRow>
                ))}
                {professorsList.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={5} align="center" sx={{ py: 3, color: '#94a3b8' }}>
                      No professors registered yet.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </TableContainer>
        </Box>
      )}

      {/* Retrain / Upload Photos Dialog */}
      <Dialog
        open={Boolean(retrainTarget)}
        onClose={() => !loading && setRetrainTarget(null)}
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle sx={{ fontWeight: 700 }}>
          Upload Face Photos — {retrainTarget?.name} ({retrainTarget?.registrationNumber})
        </DialogTitle>
        <DialogContent>
          <Typography variant="body2" sx={{ color: '#64748b', mb: 2 }}>
            Select 1 to 5 clear JPEG/PNG photos of this student to train/update their AI face embedding.
          </Typography>
          <Button variant="contained" component="label" startIcon={<UploadIcon />} size="small">
            Select Photos
            <input
              type="file"
              hidden
              multiple
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => {
                const files = Array.from(e.target.files || []);
                setRetrainPhotos(files);
                setRetrainPreviews(files.map((f) => URL.createObjectURL(f)));
              }}
            />
          </Button>
          {retrainPreviews.length > 0 && (
            <Box sx={{ display: 'flex', gap: 1, flexWrap: 'wrap', mt: 2 }}>
              {retrainPreviews.map((src, idx) => (
                <Box
                  key={idx}
                  component="img"
                  src={src}
                  alt="preview"
                  sx={{
                    width: 64,
                    height: 64,
                    objectFit: 'cover',
                    borderRadius: 2,
                    border: '2px solid #0284c7',
                  }}
                />
              ))}
            </Box>
          )}
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <Button onClick={() => setRetrainTarget(null)} disabled={loading}>
            Cancel
          </Button>
          <Button
            variant="contained"
            onClick={handleRetrainSubmit}
            disabled={loading || retrainPhotos.length === 0}
          >
            {loading ? <CircularProgress size={20} sx={{ color: '#fff' }} /> : 'Train Face Model'}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
