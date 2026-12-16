/**
 * Audit Log viewer (admin only).
 */

import { useCallback, useEffect, useState } from 'react';
import {
  Box, Button, Chip, Container, FormControl, Grid, InputLabel, MenuItem,
  Paper, Select, Table, TableBody, TableCell, TableContainer, TableHead,
  TableRow, TextField, Typography,
} from '@mui/material';
import { Refresh as RefreshIcon } from '@mui/icons-material';
import auditService from '../../services/auditService';
import { useNotification } from '../../hooks/useNotification';

const EMPTY_FILTERS = { action_type: '', severity: '', success: '', search: '' };

const AuditLogsPage = () => {
  const { showError } = useNotification();
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [appliedFilters, setAppliedFilters] = useState(EMPTY_FILTERS);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    const params = { page_size: 200 };
    if (appliedFilters.action_type) params.action_type = appliedFilters.action_type;
    if (appliedFilters.severity) params.severity = appliedFilters.severity;
    if (appliedFilters.success) params.success = appliedFilters.success;
    const result = await auditService.getAuditLogs(params);
    if (result.success) setLogs(result.data || []);
    else showError(typeof result.error === 'string' ? result.error : 'Failed to load audit logs');
    setLoading(false);
  }, [appliedFilters, showError]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  const applyFilters = (event) => {
    event.preventDefault();
    setAppliedFilters({ ...filters });
  };

  const resetFilters = () => {
    setFilters(EMPTY_FILTERS);
    setAppliedFilters(EMPTY_FILTERS);
  };

  const filteredLogs = filters.search
    ? logs.filter((log) =>
        `${log.actor_username || ''} ${log.action_type || ''} ${log.description || ''} ${log.target_type || ''}`
          .toLowerCase()
          .includes(filters.search.toLowerCase())
      )
    : logs;

  return (
    <Container maxWidth="xl" sx={{ py: 3 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 2 }}>
        <Box>
          <Typography variant="h5" fontWeight={700}>Audit Logs</Typography>
          <Typography variant="body2" color="text.secondary">
            Append-only security, financial and operational event trail.
          </Typography>
        </Box>
        <Button startIcon={<RefreshIcon />} onClick={loadLogs} disabled={loading}>
          Refresh
        </Button>
      </Box>

      <Paper component="form" onSubmit={applyFilters} sx={{ p: 2, mb: 2 }}>
        <Grid container spacing={2} alignItems="center">
          <Grid item xs={12} md={3}>
            <TextField
              fullWidth size="small" label="Search loaded results"
              value={filters.search}
              onChange={(e) => setFilters({ ...filters, search: e.target.value })}
            />
          </Grid>
          <Grid item xs={12} md={3}>
            <TextField
              fullWidth size="small" label="Action Type (e.g. financial or login)"
              value={filters.action_type}
              onChange={(e) => setFilters({ ...filters, action_type: e.target.value })}
            />
          </Grid>
          <Grid item xs={6} md={2}>
            <FormControl fullWidth size="small">
              <InputLabel>Severity</InputLabel>
              <Select
                value={filters.severity} label="Severity"
                onChange={(e) => setFilters({ ...filters, severity: e.target.value })}
              >
                <MenuItem value="">All</MenuItem>
                <MenuItem value="info">Info</MenuItem>
                <MenuItem value="warning">Warning</MenuItem>
                <MenuItem value="error">Error</MenuItem>
                <MenuItem value="critical">Critical</MenuItem>
              </Select>
            </FormControl>
          </Grid>
          <Grid item xs={6} md={2}>
            <FormControl fullWidth size="small">
              <InputLabel>Success</InputLabel>
              <Select
                value={filters.success} label="Success"
                onChange={(e) => setFilters({ ...filters, success: e.target.value })}
              >
                <MenuItem value="">All</MenuItem>
                <MenuItem value="true">Success</MenuItem>
                <MenuItem value="false">Failure</MenuItem>
              </Select>
            </FormControl>
          </Grid>
          <Grid item xs={12} md={2}>
            <Box sx={{ display: 'flex', gap: 1 }}>
              <Button type="submit" variant="contained" disabled={loading}>Apply</Button>
              <Button onClick={resetFilters} disabled={loading}>Reset</Button>
            </Box>
          </Grid>
        </Grid>
      </Paper>

      <Paper>
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Time</TableCell>
                <TableCell>Actor</TableCell>
                <TableCell>Action</TableCell>
                <TableCell>Severity</TableCell>
                <TableCell>Success</TableCell>
                <TableCell>Hotel</TableCell>
                <TableCell>Description</TableCell>
                <TableCell>IP</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {filteredLogs.map((log) => (
                <TableRow key={log.id}>
                  <TableCell>{log.action_time ? new Date(log.action_time).toLocaleString() : '—'}</TableCell>
                  <TableCell>{log.actor_username || 'system'}</TableCell>
                  <TableCell>{log.action_type}</TableCell>
                  <TableCell>
                    <Chip size="small" label={log.severity} color={log.severity === 'critical' || log.severity === 'error' ? 'error' : 'default'} />
                  </TableCell>
                  <TableCell>
                    <Chip size="small" label={log.success ? 'Yes' : 'No'} color={log.success ? 'success' : 'error'} />
                  </TableCell>
                  <TableCell>{log.hotel_name || '—'}</TableCell>
                  <TableCell>{log.description}</TableCell>
                  <TableCell>{log.ip_address || '—'}</TableCell>
                </TableRow>
              ))}
              {filteredLogs.length === 0 && (
                <TableRow>
                  <TableCell colSpan={8}>
                    <Typography color="text.secondary">No audit log entries found.</Typography>
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Paper>
    </Container>
  );
};

export default AuditLogsPage;
