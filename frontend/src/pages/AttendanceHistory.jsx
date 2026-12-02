import { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Button,
  TextField,
  Grid,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
} from '@mui/material';
import {
  Download as DownloadIcon,
  FilterAlt as FilterIcon,
} from '@mui/icons-material';
import { useAuth } from '../hooks/useAuth';
import { getAttendanceHistory, exportAttendanceCSV } from '../services/attendanceService';
import { getSubjects } from '../services/studentService';
import AttendanceTable from '../components/AttendanceTable';

export default function AttendanceHistory() {
  const { user } = useAuth();
  const [records, setRecords] = useState([]);
  const [subjects, setSubjects] = useState([]);
  const [filterSubject, setFilterSubject] = useState('');
  const [filterDate, setFilterDate] = useState('');

  useEffect(() => {
    if (!user) return;
    const teacherId = user.role === 'admin' ? undefined : (user.registrationNumber || user.uid);
    getSubjects(teacherId)
      .then((res) => setSubjects(res.subjects || []))
      .catch((err) => console.error('Error loading subjects:', err));

    loadHistory();
  }, [user]);

  const loadHistory = async () => {
    try {
      const params = {};
      if (filterSubject) params.subjectId = filterSubject;
      if (filterDate) params.date = filterDate;
      const res = await getAttendanceHistory(params);
      setRecords(res.records || []);
    } catch (err) {
      console.error('Error loading history:', err);
    }
  };

  const handleExport = async () => {
    try {
      const params = {};
      if (filterSubject) params.subjectId = filterSubject;
      if (filterDate) params.date = filterDate;
      await exportAttendanceCSV(params);
    } catch (err) {
      console.error('Export error:', err);
    }
  };

  return (
    <Box>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 4 }}>
        <Box>
          <Typography variant="h4" sx={{ fontWeight: 800 }}>
            Attendance History
          </Typography>
          <Typography variant="body2" sx={{ color: '#64748B', mt: 0.5 }}>
            View and export past attendance records
          </Typography>
        </Box>
        <Button
          id="export-csv-btn"
          variant="outlined"
          startIcon={<DownloadIcon />}
          onClick={handleExport}
          sx={{
            borderColor: '#0284c7',
            color: '#0284c7',
            bgcolor: '#f0f9ff',
            '&:hover': { borderColor: '#0369a1', bgcolor: '#e0f2fe' },
          }}
        >
          Export CSV
        </Button>
      </Box>

      <Card sx={{ mb: 3 }}>
        <CardContent sx={{ p: 3 }}>
          <Grid container spacing={2} alignItems="center">
            <Grid item xs={12} sm={4}>
              <FormControl fullWidth size="small">
                <InputLabel>Subject</InputLabel>
                <Select
                  value={filterSubject}
                  onChange={(e) => setFilterSubject(e.target.value)}
                  label="Subject"
                >
                  <MenuItem value="">All Subjects</MenuItem>
                  {subjects.map((sub) => (
                    <MenuItem key={sub.subjectId} value={sub.subjectId}>
                      {sub.subjectName}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            </Grid>
            <Grid item xs={12} sm={4}>
              <TextField
                fullWidth
                size="small"
                label="Date"
                type="date"
                value={filterDate}
                onChange={(e) => setFilterDate(e.target.value)}
                InputLabelProps={{ shrink: true }}
              />
            </Grid>
            <Grid item xs={12} sm={4}>
              <Button variant="contained" startIcon={<FilterIcon />} onClick={loadHistory} fullWidth>
                Apply Filters
              </Button>
            </Grid>
          </Grid>
        </CardContent>
      </Card>

      <Card>
        <CardContent sx={{ p: 2 }}>
          <AttendanceTable records={records} />
        </CardContent>
      </Card>
    </Box>
  );
}
