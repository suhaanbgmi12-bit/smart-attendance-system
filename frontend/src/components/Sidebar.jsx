import {
  Drawer,
  List,
  ListItem,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Toolbar,
  Box,
  Typography,
} from '@mui/material';
import {
  Dashboard as DashboardIcon,
  PlayArrow as PlayIcon,
  History as HistoryIcon,
  Person as PersonIcon,
  BarChart as ChartIcon,
} from '@mui/icons-material';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';

const DRAWER_WIDTH = 250;

const teacherMenuItems = [
  { text: 'Dashboard', icon: <DashboardIcon />, path: '/teacher' },
  { text: 'Take Attendance', icon: <PlayIcon />, path: '/teacher/attendance' },
  { text: 'History', icon: <HistoryIcon />, path: '/teacher/history' },
];

const studentMenuItems = [
  { text: 'Dashboard', icon: <DashboardIcon />, path: '/student' },
  { text: 'Profile', icon: <PersonIcon />, path: '/student/profile' },
  { text: 'Attendance Details', icon: <ChartIcon />, path: '/student/attendance' },
];

export default function Sidebar({ mobileOpen = false, onClose }) {
  const { role } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const menuItems = role === 'teacher' ? teacherMenuItems : studentMenuItems;

  const drawerContent = (
    <>
      <Toolbar />
      <Box sx={{ p: 2, pt: 3 }}>
        <Typography
          variant="caption"
          sx={{
            color: '#94a3b8',
            fontWeight: 700,
            letterSpacing: '0.08em',
            textTransform: 'uppercase',
          }}
        >
          Menu
        </Typography>
      </Box>
      <List sx={{ px: 1.5 }}>
        {menuItems.map((item) => {
          const isActive = location.pathname === item.path;
          return (
            <ListItem key={item.text} disablePadding sx={{ mb: 0.5 }}>
              <ListItemButton
                onClick={() => {
                  navigate(item.path);
                  if (onClose) onClose();
                }}
                sx={{
                  borderRadius: 2,
                  py: 1.1,
                  px: 2,
                  backgroundColor: isActive ? '#f0f9ff' : 'transparent',
                  borderLeft: isActive ? '3px solid #0284c7' : '3px solid transparent',
                  '&:hover': { backgroundColor: '#f8fafc' },
                }}
              >
                <ListItemIcon sx={{ color: isActive ? '#0284c7' : '#64748b', minWidth: 38 }}>
                  {item.icon}
                </ListItemIcon>
                <ListItemText
                  primary={item.text}
                  primaryTypographyProps={{
                    fontWeight: isActive ? 700 : 500,
                    color: isActive ? '#0284c7' : '#334155',
                    fontSize: '0.9rem',
                  }}
                />
              </ListItemButton>
            </ListItem>
          );
        })}
      </List>
    </>
  );

  return (
    <Box component="nav" sx={{ width: { md: DRAWER_WIDTH }, flexShrink: { md: 0 } }}>
      {/* Mobile temporary drawer */}
      <Drawer
        variant="temporary"
        open={mobileOpen}
        onClose={onClose}
        ModalProps={{ keepMounted: true }}
        sx={{
          display: { xs: 'block', md: 'none' },
          '& .MuiDrawer-paper': {
            width: DRAWER_WIDTH,
            boxSizing: 'border-box',
            bgcolor: '#ffffff',
            borderRight: '1px solid #e2e8f0',
          },
        }}
      >
        {drawerContent}
      </Drawer>

      {/* Desktop permanent drawer */}
      <Drawer
        variant="permanent"
        sx={{
          display: { xs: 'none', md: 'block' },
          '& .MuiDrawer-paper': {
            width: DRAWER_WIDTH,
            boxSizing: 'border-box',
            bgcolor: '#ffffff',
            borderRight: '1px solid #e2e8f0',
          },
        }}
        open
      >
        {drawerContent}
      </Drawer>
    </Box>
  );
}

export { DRAWER_WIDTH };
