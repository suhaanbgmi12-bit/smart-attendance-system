import {
  AppBar,
  Toolbar,
  Typography,
  Button,
  Box,
  Avatar,
  Chip,
  IconButton,
} from '@mui/material';
import {
  Logout as LogoutIcon,
  FaceRetouchingNatural as FaceIcon,
  Menu as MenuIcon,
} from '@mui/icons-material';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { logoutUser } from '../services/authService';

export default function Navbar({ onMenuToggle }) {
  const { user, role } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logoutUser();
    navigate('/login');
  };

  return (
    <AppBar
      position="fixed"
      sx={{
        zIndex: (theme) => theme.zIndex.drawer + 1,
        bgcolor: '#ffffff',
        color: '#0f172a',
        borderBottom: '1px solid #e2e8f0',
        boxShadow: '0 1px 3px rgba(0,0,0,0.04)',
      }}
    >
      <Toolbar sx={{ gap: 1.5 }}>
        {onMenuToggle && (
          <IconButton
            color="inherit"
            aria-label="open navigation menu"
            edge="start"
            onClick={onMenuToggle}
            sx={{ display: { md: 'none' } }}
          >
            <MenuIcon />
          </IconButton>
        )}

        <Box
          sx={{ display: 'flex', alignItems: 'center', gap: 1, cursor: 'pointer' }}
          onClick={() => {
            if (role === 'admin') navigate('/admin');
            else if (role === 'teacher') navigate('/teacher');
            else navigate('/student');
          }}
        >
          <FaceIcon sx={{ color: '#0284c7', fontSize: 30 }} />
          <Typography
            variant="h6"
            sx={{
              fontWeight: 800,
              color: '#0284c7',
              letterSpacing: '-0.02em',
            }}
          >
            SmartAttend
          </Typography>
        </Box>

        <Box sx={{ flexGrow: 1 }} />

        {user && (
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
            <Chip
              label={
                role === 'admin'
                  ? 'Admin'
                  : role === 'teacher'
                  ? 'Teacher'
                  : 'Student'
              }
              size="small"
              sx={{
                bgcolor:
                  role === 'admin'
                    ? '#e0f2fe'
                    : role === 'teacher'
                    ? '#f0f9ff'
                    : '#ecfdf5',
                color:
                  role === 'admin'
                    ? '#0369a1'
                    : role === 'teacher'
                    ? '#0284c7'
                    : '#059669',
                fontWeight: 700,
                fontSize: '0.75rem',
                border: '1px solid #bae6fd',
              }}
            />

            <Avatar
              sx={{
                width: 34,
                height: 34,
                bgcolor: '#0284c7',
                color: '#ffffff',
                fontSize: '0.85rem',
                fontWeight: 800,
              }}
            >
              {(user.name?.[0] || user.email?.[0] || 'U').toUpperCase()}
            </Avatar>

            <Box sx={{ display: { xs: 'none', md: 'block' } }}>
              <Typography variant="body2" sx={{ color: '#0f172a', fontWeight: 600, lineHeight: 1.2 }}>
                {user.name || 'User'}
              </Typography>
              <Typography variant="caption" sx={{ color: '#64748b' }}>
                {user.registrationNumber ? `ID: ${user.registrationNumber}` : user.email}
              </Typography>
            </Box>

            <Button
              size="small"
              onClick={handleLogout}
              startIcon={<LogoutIcon />}
              sx={{ color: '#64748b', '&:hover': { color: '#ef4444' }, textTransform: 'none' }}
            >
              Logout
            </Button>
          </Box>
        )}
      </Toolbar>
    </AppBar>
  );
}
