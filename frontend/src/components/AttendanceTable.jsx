import {
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Chip,
  Typography,
  Box,
} from '@mui/material';

/**
 * AttendanceTable — displays attendance records in a clean, styled table.
 */
export default function AttendanceTable({ records = [], showSubject = true }) {
  if (records.length === 0) {
    return (
      <Box sx={{ textAlign: 'center', py: 5, color: '#94a3b8' }}>
        <Typography variant="body2" sx={{ fontWeight: 600 }}>
          No attendance records found yet.
        </Typography>
        <Typography variant="caption" sx={{ color: '#cbd5e1' }}>
          When attendance sessions are completed, records will appear here.
        </Typography>
      </Box>
    );
  }

  return (
    <TableContainer
      component={Paper}
      sx={{
        bgcolor: '#ffffff',
        borderRadius: 2,
        border: '1px solid #e2e8f0',
        boxShadow: 'none',
      }}
    >
      <Table>
        <TableHead sx={{ bgcolor: '#f8fafc' }}>
          <TableRow>
            <TableCell sx={{ color: '#475569', fontWeight: 700, borderColor: '#e2e8f0' }}>
              Reg. Number
            </TableCell>
            <TableCell sx={{ color: '#475569', fontWeight: 700, borderColor: '#e2e8f0' }}>
              Student Name
            </TableCell>
            {showSubject && (
              <TableCell sx={{ color: '#475569', fontWeight: 700, borderColor: '#e2e8f0' }}>
                Subject
              </TableCell>
            )}
            <TableCell sx={{ color: '#475569', fontWeight: 700, borderColor: '#e2e8f0' }}>
              Date
            </TableCell>
            <TableCell sx={{ color: '#475569', fontWeight: 700, borderColor: '#e2e8f0' }}>
              Time
            </TableCell>
            <TableCell sx={{ color: '#475569', fontWeight: 700, borderColor: '#e2e8f0' }}>
              Status
            </TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {records.map((record, index) => (
            <TableRow
              key={record.id || index}
              hover
              sx={{
                '&:hover': { bgcolor: '#f0f9ff' },
                transition: 'background-color 0.15s',
              }}
            >
              <TableCell sx={{ borderColor: '#e2e8f0', fontWeight: 700, color: '#0284c7' }}>
                {record.studentId}
              </TableCell>
              <TableCell sx={{ borderColor: '#e2e8f0', fontWeight: 600, color: '#0f172a' }}>
                {record.studentName || record.studentId}
              </TableCell>
              {showSubject && (
                <TableCell sx={{ borderColor: '#e2e8f0', color: '#475569' }}>
                  {record.subjectId}
                </TableCell>
              )}
              <TableCell sx={{ borderColor: '#e2e8f0', color: '#64748b' }}>
                {record.date}
              </TableCell>
              <TableCell sx={{ borderColor: '#e2e8f0', color: '#64748b' }}>
                {record.time}
              </TableCell>
              <TableCell sx={{ borderColor: '#e2e8f0' }}>
                <Chip
                  label={record.status || 'present'}
                  size="small"
                  sx={{
                    bgcolor: record.status === 'present' ? '#ecfdf5' : '#fef2f2',
                    color: record.status === 'present' ? '#059669' : '#dc2626',
                    fontWeight: 700,
                    fontSize: '0.75rem',
                    border: `1px solid ${record.status === 'present' ? '#a7f3d0' : '#fecaca'}`,
                  }}
                />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}
