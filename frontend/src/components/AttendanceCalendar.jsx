import { Box, Typography, Tooltip } from '@mui/material';
import { useMemo } from 'react';

/**
 * AttendanceCalendar — heatmap-style calendar showing attendance days.
 */
export default function AttendanceCalendar({ records = [] }) {
  const calendarData = useMemo(() => {
    const today = new Date();
    const year = today.getFullYear();
    const month = today.getMonth();

    const dayCounts = {};
    records.forEach((record) => {
      if (record.date && (record.status === 'present' || record.status === 'late' || !record.status)) {
        dayCounts[record.date] = (dayCounts[record.date] || 0) + 1;
      }
    });

    const firstDay = new Date(year, month, 1).getDay();
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const monthName = today.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });

    const days = [];
    for (let i = 0; i < firstDay; i++) {
      days.push({ day: null, date: null, count: 0 });
    }
    for (let d = 1; d <= daysInMonth; d++) {
      const dateStr = `${year}-${String(month + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
      days.push({ day: d, date: dateStr, count: dayCounts[dateStr] || 0 });
    }

    return { days, monthName };
  }, [records]);

  const getColor = (count) => {
    if (count === 0) return '#f1f5f9';
    if (count === 1) return '#bae6fd';
    if (count <= 3) return '#38bdf8';
    return '#0284c7';
  };

  const weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

  return (
    <Box>
      <Typography variant="h6" sx={{ fontWeight: 700, mb: 2, fontSize: '1rem', color: '#0f172a' }}>
        {calendarData.monthName}
      </Typography>

      <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(7, 1fr)', gap: 0.5, mb: 0.5 }}>
        {weekdays.map((day) => (
          <Box
            key={day}
            sx={{
              textAlign: 'center',
              fontSize: '0.7rem',
              color: '#64748b',
              fontWeight: 600,
              py: 0.5,
            }}
          >
            {day}
          </Box>
        ))}
      </Box>

      <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(7, 1fr)', gap: 0.5 }}>
        {calendarData.days.map((cell, idx) => (
          <Tooltip
            key={idx}
            title={cell.day ? `${cell.date}: ${cell.count} classes` : ''}
            arrow
          >
            <Box
              sx={{
                aspectRatio: '1',
                borderRadius: 1.5,
                bgcolor: cell.day ? getColor(cell.count) : 'transparent',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontSize: '0.75rem',
                color: cell.count > 1 ? '#ffffff' : cell.count === 1 ? '#0369a1' : '#64748b',
                fontWeight: cell.count > 0 ? 700 : 500,
                cursor: cell.day ? 'pointer' : 'default',
                transition: 'all 0.2s ease',
                '&:hover': cell.day
                  ? {
                      transform: 'scale(1.06)',
                      boxShadow: '0 2px 6px rgba(2, 132, 199, 0.2)',
                    }
                  : {},
              }}
            >
              {cell.day}
            </Box>
          </Tooltip>
        ))}
      </Box>

      <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mt: 2, justifyContent: 'center' }}>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
          <Box sx={{ width: 12, height: 12, borderRadius: 0.5, bgcolor: '#f1f5f9', border: '1px solid #cbd5e1' }} />
          <Typography variant="caption" sx={{ color: '#64748b' }}>No record</Typography>
        </Box>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
          <Box sx={{ width: 12, height: 12, borderRadius: 0.5, bgcolor: '#38bdf8' }} />
          <Typography variant="caption" sx={{ color: '#64748b' }}>Present</Typography>
        </Box>
      </Box>
    </Box>
  );
}
