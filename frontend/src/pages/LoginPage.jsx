import { useState, useEffect } from 'react';
import {
  Box,
  Card,
  CardContent,
  TextField,
  Button,
  Typography,
  Alert,
  CircularProgress,
  InputAdornment,
  IconButton,
  Divider,
  FormControlLabel,
  Checkbox,
} from '@mui/material';
import {
  Visibility,
  VisibilityOff,
  Badge as BadgeIcon,
  Lock as LockIcon,
  FaceRetouchingNatural as FaceIcon,
  Login as LoginIcon,
} from '@mui/icons-material';
import { useNavigate } from 'react-router-dom';
import { loginDynamic } from '../services/authService';
import { useAuth } from '../hooks/useAuth';

const SHOW_DEMO_QUICK_FILL = import.meta.env.VITE_ENABLE_DEMO_QUICK_FILL === 'true';

export default function LoginPage() {
  const { user, role } = useAuth();
  const navigate = useNavigate();

  const [id, setId] = useState(() => localStorage.getItem('smartattend_saved_id') || '');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (user && role) {
      if (role === 'admin') navigate('/admin');
      else if (role === 'teacher') navigate('/teacher');
      else if (role === 'student') navigate('/student');
    }
  }, [user, role, navigate]);

  const handleLogin = async (e) => {
    if (e) e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const loggedUser = await loginDynamic(id, password);

      if (rememberMe) {
        localStorage.setItem('smartattend_saved_id', id.trim());
      } else {
        localStorage.removeItem('smartattend_saved_id');
      }

      if (loggedUser.role === 'admin') {
        navigate('/admin');
      } else if (loggedUser.role === 'teacher') {
        navigate('/teacher');
      } else {
        navigate('/student');
      }
    } catch (err) {
      setError(err.message || 'Login failed. Please check your credentials.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Box
      sx={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        background: 'linear-gradient(135deg, #f0f9ff 0%, #e0f2fe 50%, #f8fafc 100%)',
        p: 2,
      }}
    >
      <Card
        sx={{
          width: '100%',
          maxWidth: 440,
          bgcolor: '#ffffff',
          borderRadius: 3,
          border: '1px solid #bae6fd',
          boxShadow: '0 8px 30px rgba(2, 132, 199, 0.08)',
        }}
      >
        <Box sx={{ textAlign: 'center', pt: 4, pb: 2, px: 3 }}>
          <Box
            sx={{
              display: 'inline-flex',
              p: 1.5,
              borderRadius: 3,
              bgcolor: '#e0f2fe',
              color: '#0284c7',
              mb: 1.5,
            }}
          >
            <FaceIcon sx={{ fontSize: 36 }} />
          </Box>
          <Typography
            variant="h4"
            sx={{
              fontWeight: 800,
              color: '#0284c7',
              mb: 0.5,
              letterSpacing: '-0.02em',
            }}
          >
            SmartAttend
          </Typography>
          <Typography variant="body2" sx={{ color: '#64748b' }}>
            Face Recognition Attendance System
          </Typography>
        </Box>

        <CardContent sx={{ px: 3.5, pb: 4, pt: 1 }}>
          {error && (
            <Alert
              severity="error"
              onClose={() => setError('')}
              sx={{ mb: 2.5, borderRadius: 2, fontSize: '0.85rem' }}
            >
              {error}
            </Alert>
          )}

          <Box component="form" onSubmit={handleLogin}>
            <TextField
              id="id-input"
              fullWidth
              label="Registration No. / ID"
              placeholder="e.g. 12401883, 12345, or admin"
              value={id}
              onChange={(e) => setId(e.target.value)}
              required
              autoComplete="username"
              sx={{ mb: 2.5 }}
              InputProps={{
                startAdornment: (
                  <InputAdornment position="start">
                    <BadgeIcon sx={{ color: '#0284c7', fontSize: 20 }} />
                  </InputAdornment>
                ),
              }}
            />

            <TextField
              id="password-input"
              fullWidth
              label="Password"
              type={showPassword ? 'text' : 'password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="current-password"
              sx={{ mb: 1.5 }}
              InputProps={{
                startAdornment: (
                  <InputAdornment position="start">
                    <LockIcon sx={{ color: '#0284c7', fontSize: 20 }} />
                  </InputAdornment>
                ),
                endAdornment: (
                  <InputAdornment position="end">
                    <IconButton
                      onClick={() => setShowPassword(!showPassword)}
                      edge="end"
                      size="small"
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      sx={{ color: '#64748b' }}
                    >
                      {showPassword ? <VisibilityOff /> : <Visibility />}
                    </IconButton>
                  </InputAdornment>
                ),
              }}
            />

            <FormControlLabel
              control={
                <Checkbox
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  size="small"
                  sx={{ color: '#0284c7', '&.Mui-checked': { color: '#0284c7' } }}
                />
              }
              label={
                <Typography variant="body2" sx={{ color: '#64748b', fontSize: '0.85rem' }}>
                  Remember login ID on this device
                </Typography>
              }
              sx={{ mb: 2.5 }}
            />

            <Button
              id="login-button"
              type="submit"
              fullWidth
              variant="contained"
              size="large"
              disabled={loading}
              startIcon={!loading && <LoginIcon />}
              sx={{
                py: 1.3,
                fontSize: '1rem',
                fontWeight: 700,
                borderRadius: 2,
                bgcolor: '#0284c7',
                '&:hover': { bgcolor: '#0369a1' },
              }}
            >
              {loading ? <CircularProgress size={24} sx={{ color: '#fff' }} /> : 'Sign In'}
            </Button>
          </Box>

          {SHOW_DEMO_QUICK_FILL && (
            <>
              <Divider sx={{ my: 3, borderColor: '#e2e8f0' }}>
                <Typography variant="caption" sx={{ color: '#94a3b8', fontWeight: 600 }}>
                  DEV QUICK FILL (ID ONLY)
                </Typography>
              </Divider>

              <Box sx={{ display: 'flex', gap: 1, justifyContent: 'center', flexWrap: 'wrap' }}>
                <Button size="small" variant="outlined" onClick={() => setId('12401883')}>
                  Student (12401883)
                </Button>
                <Button size="small" variant="outlined" onClick={() => setId('12345')}>
                  Professor (12345)
                </Button>
                <Button size="small" variant="outlined" onClick={() => setId('admin')}>
                  Admin (admin)
                </Button>
              </Box>
            </>
          )}

          <Typography
            variant="caption"
            sx={{
              display: 'block',
              textAlign: 'center',
              mt: 2.5,
              color: '#94a3b8',
              fontSize: '0.75rem',
            }}
          >
            Role is resolved automatically from your verified institutional ID.
          </Typography>
        </CardContent>
      </Card>
    </Box>
  );
}
