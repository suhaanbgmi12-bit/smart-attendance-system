import {
  List,
  ListItem,
  ListItemAvatar,
  ListItemText,
  Avatar,
  Typography,
  Box,
  Chip,
  Fade,
} from '@mui/material';
import {
  CheckCircle as CheckIcon,
  Person as PersonIcon,
} from '@mui/icons-material';

/**
 * RecognizedList — shows students recognized during a live session.
 * Each entry animates in when a new student is detected.
 */
export default function RecognizedList({ students = [] }) {
  return (
    <Box>
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 2 }}>
        <Typography variant="h6" sx={{ fontWeight: 700, fontSize: '1rem' }}>
          Recognized Students
        </Typography>
        <Chip
          label={`${students.length} marked`}
          size="small"
          sx={{
            bgcolor: 'rgba(0, 230, 118, 0.1)',
            color: '#00E676',
            fontWeight: 700,
          }}
        />
      </Box>

      {students.length === 0 ? (
        <Box
          sx={{
            textAlign: 'center',
            py: 4,
            color: '#64748B',
          }}
        >
          <PersonIcon sx={{ fontSize: 48, mb: 1, opacity: 0.4 }} />
          <Typography variant="body2">
            Waiting for students to be recognized...
          </Typography>
        </Box>
      ) : (
        <List sx={{ maxHeight: 400, overflow: 'auto', p: 0 }}>
          {students.map((student, index) => (
            <Fade in key={student.registrationNumber} timeout={500}>
              <ListItem
                sx={{
                  mb: 1,
                  borderRadius: 2,
                  bgcolor: 'rgba(0, 230, 118, 0.06)',
                  border: '1px solid rgba(0, 230, 118, 0.15)',
                  transition: 'all 0.3s ease',
                  '&:hover': {
                    bgcolor: 'rgba(0, 230, 118, 0.1)',
                  },
                }}
              >
                <ListItemAvatar>
                  <Avatar
                    sx={{
                      bgcolor: 'rgba(0, 230, 118, 0.15)',
                      color: '#00E676',
                    }}
                  >
                    <CheckIcon />
                  </Avatar>
                </ListItemAvatar>
                <ListItemText
                  primary={
                    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                      <Typography variant="body1" sx={{ fontWeight: 600 }}>
                        {student.name}
                      </Typography>
                      <Chip
                        label={`${(student.confidence * 100).toFixed(1)}%`}
                        size="small"
                        sx={{
                          height: 20,
                          fontSize: '0.7rem',
                          bgcolor: 'rgba(108, 99, 255, 0.15)',
                          color: '#8B83FF',
                          fontWeight: 700,
                        }}
                      />
                    </Box>
                  }
                  secondary={
                    <Typography variant="caption" sx={{ color: '#64748B' }}>
                      {student.registrationNumber} • {student.time}
                    </Typography>
                  }
                />
              </ListItem>
            </Fade>
          ))}
        </List>
      )}
    </Box>
  );
}
