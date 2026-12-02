import { Box, Typography } from '@mui/material';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';

const COLORS = ['#0284c7', '#0ea5e9', '#38bdf8', '#0369a1', '#7dd3fc', '#0284c7'];

/**
 * AttendanceChart — bar chart showing subject-wise attendance percentage.
 */
export default function AttendanceChart({ subjectStats = {} }) {
  const data = Object.entries(subjectStats).map(([subject, stats], index) => ({
    subject,
    percentage: stats.percentage || 0,
    present: stats.present || 0,
    total: stats.total || 0,
    color: COLORS[index % COLORS.length],
  }));

  if (data.length === 0) {
    return (
      <Box sx={{ textAlign: 'center', py: 4, color: '#94a3b8' }}>
        <Typography>No subject attendance data available</Typography>
      </Box>
    );
  }

  const CustomTooltip = ({ active, payload }) => {
    if (active && payload && payload.length) {
      const d = payload[0].payload;
      return (
        <Box
          sx={{
            bgcolor: '#ffffff',
            border: '1px solid #bae6fd',
            borderRadius: 2,
            boxShadow: '0 4px 12px rgba(2, 132, 199, 0.1)',
            p: 1.5,
          }}
        >
          <Typography variant="body2" sx={{ fontWeight: 700, color: '#0f172a' }}>
            {d.subject}
          </Typography>
          <Typography variant="caption" sx={{ color: '#0284c7', fontWeight: 600 }}>
            {d.present}/{d.total} classes attended • {d.percentage}%
          </Typography>
        </Box>
      );
    }
    return null;
  };

  return (
    <Box>
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={data} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
          <XAxis
            dataKey="subject"
            tick={{ fill: '#64748b', fontSize: 12 }}
            axisLine={{ stroke: '#e2e8f0' }}
          />
          <YAxis
            domain={[0, 100]}
            tick={{ fill: '#64748b', fontSize: 12 }}
            axisLine={{ stroke: '#e2e8f0' }}
            tickFormatter={(value) => `${value}%`}
          />
          <Tooltip content={<CustomTooltip />} />
          <Bar dataKey="percentage" radius={[6, 6, 0, 0]} barSize={36}>
            {data.map((entry, index) => (
              <Cell key={index} fill={entry.color} fillOpacity={0.9} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </Box>
  );
}
