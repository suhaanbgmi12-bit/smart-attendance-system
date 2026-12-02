import { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Grid,
  Avatar,
  Chip,
  Divider,
  CircularProgress,
  Alert,
} from '@mui/material';
import {
  Person as PersonIcon,
  Email as EmailIcon,
  School as SchoolIcon,
  Badge as BadgeIcon,
} from '@mui/icons-material';
import { useAuth } from '../hooks/useAuth';
import { fetchCurrentUser } from '../services/authService';
import { getStudent } from '../services/studentService';

export default function StudentProfile() {
  const { user } = useAuth();
  const [profile, setProfile] = useState(user);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    async function loadProfile() {
      if (!user) {
        setLoading(false);
        return;
      }
      try {
        const me = await fetchCurrentUser();
        let merged = { ...user, ...me };
        const regNumber = merged.registrationNumber;
        if (regNumber) {
          try {
            const studentRes = await getStudent(regNumber);
            if (studentRes?.student) {
              merged = { ...merged, ...studentRes.student };
            }
          } catch {
            // Keep auth profile if student record details are partial
          }
        }
        if (!cancelled) setProfile(merged);
      } catch (err) {
        if (!cancelled) setError(err.response?.data?.detail || 'Could not refresh profile.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    loadProfile();
    return () => {
      cancelled = true;
    };
  }, [user]);

  if (loading) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', py: 8 }}>
        <CircularProgress sx={{ color: '#0284c7' }} />
      </Box>
    );
  }

  const InfoRow = ({ icon, label, value }) => (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, py: 1.5 }}>
      <Box sx={{ color: '#0284c7', display: 'flex' }}>{icon}</Box>
      <Box>
        <Typography variant="caption" sx={{ color: '#64748b', fontWeight: 600 }}>
          {label}
        </Typography>
        <Typography variant="body1" sx={{ fontWeight: 600, color: '#0f172a' }}>
          {value || 'Not set'}
        </Typography>
      </Box>
    </Box>
  );

  return (
    <Box>
      <Typography variant="h4" sx={{ fontWeight: 800, mb: 4, color: '#0f172a' }}>
        My Profile
      </Typography>

      {error && (
        <Alert severity="warning" sx={{ mb: 3, borderRadius: 2 }}>
          {error}
        </Alert>
      )}

      <Grid container spacing={3}>
        <Grid item xs={12} md={5}>
          <Card sx={{ border: '1px solid #e0f2fe' }}>
            <CardContent sx={{ p: 4, textAlign: 'center' }}>
              <Avatar
                sx={{
                  width: 112,
                  height: 112,
                  mx: 'auto',
                  mb: 2,
                  bgcolor: '#0284c7',
                  color: '#ffffff',
                  fontSize: '2.5rem',
                  fontWeight: 800,
                  boxShadow: '0 8px 24px rgba(2, 132, 199, 0.25)',
                }}
              >
                {(profile?.name?.[0] || user?.email?.[0] || 'S').toUpperCase()}
              </Avatar>
              <Typography variant="h5" sx={{ fontWeight: 700, mb: 1, color: '#0f172a' }}>
                {profile?.name || 'Student'}
              </Typography>
              <Chip
                label="Student"
                size="small"
                sx={{
                  bgcolor: '#ecfdf5',
                  color: '#059669',
                  border: '1px solid #a7f3d0',
                  fontWeight: 700,
                }}
              />
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={7}>
          <Card sx={{ border: '1px solid #e0f2fe' }}>
            <CardContent sx={{ p: 4 }}>
              <Typography variant="h6" sx={{ fontWeight: 700, mb: 2, color: '#0f172a' }}>
                Personal Information
              </Typography>
              <Divider sx={{ mb: 2, borderColor: '#e2e8f0' }} />

              <InfoRow
                icon={<BadgeIcon />}
                label="Registration Number"
                value={profile?.registrationNumber}
              />
              <InfoRow
                icon={<PersonIcon />}
                label="Full Name"
                value={profile?.name}
              />
              <InfoRow
                icon={<EmailIcon />}
                label="Email"
                value={profile?.email || user?.email}
              />
              <InfoRow
                icon={<SchoolIcon />}
                label="Branch"
                value={profile?.branch}
              />
              <InfoRow
                icon={<SchoolIcon />}
                label="Semester"
                value={profile?.semester}
              />
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}
