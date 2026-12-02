import { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Grid,
  CircularProgress,
  LinearProgress,
  Chip,
  Divider,
  Alert,
} from '@mui/material';
import {
  VerifiedUser as SafeIcon,
  Warning as WarningIcon,
  Class as ClassIcon,
} from '@mui/icons-material';
import { useAuth } from '../hooks/useAuth';
import { getStudentStats } from '../services/attendanceService';
import AttendanceChart from '../components/AttendanceChart';
import AttendanceCalendar from '../components/AttendanceCalendar';
import AttendanceTable from '../components/AttendanceTable';

export default function StudentDashboard() {
  const { user } = useAuth();
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const studentReg = user?.registrationNumber || user?.uid?.replace(/^student_/, '') || '';

  useEffect(() => {
    if (!studentReg) {
      setLoading(false);
      return;
    }

    let cancelled = false;
    async function loadStats() {
      setLoading(true);
      setError('');
      try {
        const res = await getStudentStats(studentReg);
        if (!cancelled) {
          setStats(
            res?.stats || {
              overall: 0,
              totalPresent: 0,
              totalSessions: 0,
              subjects: {},
              recentRecords: [],
            }
          );
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.response?.data?.detail || 'Unable to load attendance statistics.');
          setStats({
            overall: 0,
            totalPresent: 0,
            totalSessions: 0,
            subjects: {},
            recentRecords: [],
          });
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadStats();
    return () => {
      cancelled = true;
    };
  }, [studentReg]);

  const overall = stats?.overall || 0;
  const totalPresent = stats?.totalPresent || 0;
  const totalSessions = stats?.totalSessions || 0;
  const totalMissed = Math.max(0, totalSessions - totalPresent);
  const isEligible = totalSessions > 0 ? overall >= 75 : true;

  return (
    <Box sx={{ pb: 4 }}>
      <Box
        sx={{
          mb: 3.5,
          pb: 2,
          borderBottom: '1px solid #e2e8f0',
        }}
      >
        <Typography variant="h5" sx={{ fontWeight: 800, color: '#0f172a' }}>
          Student Attendance Portal
        </Typography>
        <Typography variant="body2" sx={{ color: '#64748b', mt: 0.5 }}>
          Student: <strong>{user?.name || 'Student'}</strong> • Reg No: <strong>{studentReg}</strong> • {user?.branch || 'IoT & Automation'} ({user?.semester || '5th'} Sem)
        </Typography>
      </Box>

      {error && (
        <Alert severity="error" onClose={() => setError('')} sx={{ mb: 3, borderRadius: 2 }}>
          {error}
        </Alert>
      )}

      {loading ? (
        <Box sx={{ display: 'flex', justifyContent: 'center', py: 8 }}>
          <CircularProgress sx={{ color: '#0284c7' }} />
        </Box>
      ) : (
        <Grid container spacing={3}>
          {/* 1. Aggregate Gauge */}
          <Grid item xs={12} md={4}>
            <Card sx={{ height: '100%', border: '1px solid #e0f2fe' }}>
              <Box
                sx={{
                  height: 4,
                  bgcolor: totalSessions === 0 ? '#94a3b8' : overall >= 75 ? '#10b981' : '#ef4444',
                }}
              />
              <CardContent sx={{ p: 3, textAlign: 'center' }}>
                <Typography
                  variant="caption"
                  sx={{
                    color: '#64748b',
                    fontWeight: 700,
                    letterSpacing: '0.06em',
                    textTransform: 'uppercase',
                    display: 'block',
                    mb: 2.5,
                  }}
                >
                  Aggregate Attendance
                </Typography>

                <Box sx={{ position: 'relative', display: 'inline-flex', mb: 2 }}>
                  <CircularProgress
                    variant="determinate"
                    value={100}
                    size={160}
                    thickness={5}
                    sx={{ color: '#e0f2fe' }}
                  />
                  <CircularProgress
                    variant="determinate"
                    value={overall}
                    size={160}
                    thickness={5}
                    sx={{
                      color: totalSessions === 0 ? '#94a3b8' : overall >= 75 ? '#0284c7' : '#ef4444',
                      position: 'absolute',
                      left: 0,
                      '& .MuiCircularProgress-circle': { strokeLinecap: 'round' },
                    }}
                  />
                  <Box
                    sx={{
                      top: 0,
                      left: 0,
                      bottom: 0,
                      right: 0,
                      position: 'absolute',
                      display: 'flex',
                      flexDirection: 'column',
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                  >
                    <Typography
                      variant="h3"
                      sx={{
                        fontWeight: 800,
                        color: totalSessions === 0 ? '#64748b' : overall >= 75 ? '#0284c7' : '#ef4444',
                        lineHeight: 1,
                      }}
                    >
                      {overall}%
                    </Typography>
                    <Typography variant="caption" sx={{ color: '#64748b', mt: 0.5, fontWeight: 600 }}>
                      Overall
                    </Typography>
                  </Box>
                </Box>

                <Box sx={{ mb: 2.5 }}>
                  {totalSessions === 0 ? (
                    <Chip
                      label="No Sessions Held Yet"
                      size="small"
                      sx={{ bgcolor: '#f1f5f9', color: '#64748b', fontWeight: 600 }}
                    />
                  ) : (
                    <Chip
                      icon={isEligible ? <SafeIcon /> : <WarningIcon />}
                      label={isEligible ? 'Eligible for Examination (≥75%)' : 'Attendance Shortage (<75%)'}
                      size="small"
                      sx={{
                        bgcolor: isEligible ? '#ecfdf5' : '#fef2f2',
                        color: isEligible ? '#059669' : '#dc2626',
                        border: `1px solid ${isEligible ? '#a7f3d0' : '#fecaca'}`,
                        fontWeight: 700,
                      }}
                    />
                  )}
                </Box>

                <Divider sx={{ my: 2, borderColor: '#e2e8f0' }} />

                <Grid container spacing={1}>
                  <Grid item xs={4}>
                    <Typography variant="h6" sx={{ fontWeight: 800, color: '#10b981' }}>
                      {totalPresent}
                    </Typography>
                    <Typography variant="caption" sx={{ color: '#64748b', fontWeight: 600 }}>
                      Attended
                    </Typography>
                  </Grid>
                  <Grid item xs={4}>
                    <Typography variant="h6" sx={{ fontWeight: 800, color: '#ef4444' }}>
                      {totalMissed}
                    </Typography>
                    <Typography variant="caption" sx={{ color: '#64748b', fontWeight: 600 }}>
                      Missed
                    </Typography>
                  </Grid>
                  <Grid item xs={4}>
                    <Typography variant="h6" sx={{ fontWeight: 800, color: '#0284c7' }}>
                      {totalSessions}
                    </Typography>
                    <Typography variant="caption" sx={{ color: '#64748b', fontWeight: 600 }}>
                      Conducted
                    </Typography>
                  </Grid>
                </Grid>
              </CardContent>
            </Card>
          </Grid>

          {/* 2. Subject-wise Chart */}
          <Grid item xs={12} md={5}>
            <Card sx={{ height: '100%', border: '1px solid #e0f2fe' }}>
              <CardContent sx={{ p: 3 }}>
                <Typography variant="h6" sx={{ fontWeight: 700, mb: 1, color: '#0f172a' }}>
                  Subject-wise Attendance Rates
                </Typography>
                {Object.keys(stats?.subjects || {}).length > 0 ? (
                  <AttendanceChart subjectStats={stats?.subjects || {}} />
                ) : (
                  <Box
                    sx={{
                      height: 240,
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'center',
                      alignItems: 'center',
                      bgcolor: '#f8fafc',
                      borderRadius: 2,
                      border: '1px dashed #cbd5e1',
                    }}
                  >
                    <ClassIcon sx={{ fontSize: 48, color: '#94a3b8', mb: 1 }} />
                    <Typography variant="body2" sx={{ color: '#64748b', fontWeight: 600 }}>
                      No attendance records logged yet
                    </Typography>
                    <Typography variant="caption" sx={{ color: '#94a3b8', px: 2, textAlign: 'center' }}>
                      Once your professors complete sessions, subject rates appear here.
                    </Typography>
                  </Box>
                )}
              </CardContent>
            </Card>
          </Grid>

          {/* 3. Monthly Attendance Calendar */}
          <Grid item xs={12} md={3}>
            <Card sx={{ height: '100%', border: '1px solid #e0f2fe' }}>
              <CardContent sx={{ p: 3 }}>
                <AttendanceCalendar records={stats?.recentRecords || []} />
              </CardContent>
            </Card>
          </Grid>

          {/* 4. Per-subject Cards */}
          <Grid item xs={12}>
            <Typography variant="h6" sx={{ fontWeight: 700, mb: 2, color: '#0f172a' }}>
              Course Attendance Breakdown
            </Typography>
            {Object.keys(stats?.subjects || {}).length > 0 ? (
              <Grid container spacing={2}>
                {Object.entries(stats?.subjects || {}).map(([sName, sData]) => {
                  const pct = sData.percentage || 0;
                  const hasSessions = sData.total > 0;
                  const color = hasSessions ? (pct >= 75 ? '#0284c7' : '#ef4444') : '#94a3b8';

                  return (
                    <Grid item xs={12} sm={6} md={3} key={sName}>
                      <Card sx={{ p: 2.5, border: '1px solid #e2e8f0', bgcolor: '#ffffff' }}>
                        <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 1 }}>
                          <Chip
                            label={sData.subjectId || 'COURSE'}
                            size="small"
                            sx={{ bgcolor: '#e0f2fe', color: '#0369a1', fontWeight: 700 }}
                          />
                          <Typography variant="h6" sx={{ fontWeight: 800, color }}>
                            {pct}%
                          </Typography>
                        </Box>

                        <Typography
                          variant="body2"
                          sx={{ fontWeight: 700, color: '#0f172a', mb: 1.5, minHeight: 38 }}
                        >
                          {sName}
                        </Typography>

                        <LinearProgress
                          variant="determinate"
                          value={Math.min(pct, 100)}
                          sx={{
                            height: 6,
                            borderRadius: 3,
                            bgcolor: '#e2e8f0',
                            mb: 1.5,
                            '& .MuiLinearProgress-bar': { bgcolor: color },
                          }}
                        />

                        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <Typography variant="caption" sx={{ color: '#64748b' }}>
                            Attended: <strong>{sData.present}</strong> / {sData.total}
                          </Typography>
                          <Chip
                            label={!hasSessions ? 'No classes' : pct >= 75 ? 'Safe' : 'Shortage'}
                            size="small"
                            sx={{
                              height: 20,
                              fontSize: '0.65rem',
                              fontWeight: 700,
                              bgcolor: !hasSessions ? '#f1f5f9' : pct >= 75 ? '#ecfdf5' : '#fef2f2',
                              color: !hasSessions ? '#64748b' : pct >= 75 ? '#059669' : '#dc2626',
                            }}
                          />
                        </Box>
                      </Card>
                    </Grid>
                  );
                })}
              </Grid>
            ) : (
              <Card sx={{ p: 3, border: '1px dashed #cbd5e1', bgcolor: '#f8fafc', textAlign: 'center' }}>
                <Typography variant="body2" sx={{ color: '#64748b' }}>
                  No subject attendance data available yet.
                </Typography>
              </Card>
            )}
          </Grid>

          {/* 5. Recent Attendance Log */}
          <Grid item xs={12}>
            <Card sx={{ border: '1px solid #e0f2fe' }}>
              <CardContent sx={{ p: 3 }}>
                <Typography variant="h6" sx={{ fontWeight: 700, mb: 2, color: '#0f172a' }}>
                  Recent Attendance Log
                </Typography>
                <AttendanceTable records={stats?.recentRecords || []} showSubject={true} />
              </CardContent>
            </Card>
          </Grid>
        </Grid>
      )}
    </Box>
  );
}
