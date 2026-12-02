import { useState, useEffect, useRef } from 'react';
import { Box, Typography, CircularProgress } from '@mui/material';

/**
 * CountdownTimer — circular countdown display for attendance sessions.
 */
export default function CountdownTimer({ endTime, durationMinutes = 5, isActive, onTimeUp }) {
  const [timeRemaining, setTimeRemaining] = useState(0);
  const [totalDuration, setTotalDuration] = useState(durationMinutes * 60);
  const firedRef = useRef(false);

  useEffect(() => {
    firedRef.current = false;
    if (!endTime || !isActive) {
      setTimeRemaining(0);
      return;
    }

    const endMs = new Date(endTime).getTime();
    if (Number.isNaN(endMs)) {
      setTimeRemaining(0);
      return;
    }

    const initialRemaining = Math.max(0, Math.floor((endMs - Date.now()) / 1000));
    setTotalDuration(Math.max(initialRemaining, durationMinutes * 60));
    setTimeRemaining(initialRemaining);

    const interval = setInterval(() => {
      const remaining = Math.max(0, Math.floor((endMs - Date.now()) / 1000));
      setTimeRemaining(remaining);

      if (remaining <= 0) {
        clearInterval(interval);
        if (!firedRef.current && onTimeUp) {
          firedRef.current = true;
          onTimeUp();
        }
      }
    }, 1000);

    return () => clearInterval(interval);
  }, [endTime, durationMinutes, isActive, onTimeUp]);

  const minutes = Math.floor(timeRemaining / 60);
  const seconds = timeRemaining % 60;
  const progress = totalDuration > 0 ? Math.min(100, (timeRemaining / totalDuration) * 100) : 0;

  const getColor = () => {
    if (!isActive) return '#94a3b8';
    if (timeRemaining <= 30) return '#ef4444';
    if (timeRemaining <= 60) return '#f59e0b';
    return '#0284c7';
  };

  return (
    <Box
      sx={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: 1,
      }}
    >
      <Box sx={{ position: 'relative', display: 'inline-flex' }}>
        <CircularProgress
          variant="determinate"
          value={100}
          size={140}
          thickness={4}
          sx={{ color: '#e2e8f0' }}
        />
        <CircularProgress
          variant="determinate"
          value={progress}
          size={140}
          thickness={4}
          sx={{
            color: getColor(),
            position: 'absolute',
            left: 0,
            transition: 'color 0.5s ease',
            '& .MuiCircularProgress-circle': {
              strokeLinecap: 'round',
              transition: 'stroke-dashoffset 0.5s ease',
            },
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
              color: getColor(),
              fontFamily: '"Inter", monospace',
              lineHeight: 1,
              transition: 'color 0.5s ease',
            }}
          >
            {String(minutes).padStart(2, '0')}:{String(seconds).padStart(2, '0')}
          </Typography>
          <Typography
            variant="caption"
            sx={{ color: '#64748b', fontWeight: 600, mt: 0.5 }}
          >
            {isActive ? 'REMAINING' : 'ENDED'}
          </Typography>
        </Box>
      </Box>
    </Box>
  );
}
