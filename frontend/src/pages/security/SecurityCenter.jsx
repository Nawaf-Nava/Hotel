/**
 * Security Center: live security alerts and administrator monitoring overview.
 */

import { useCallback, useEffect, useState } from 'react';
import {
  Alert, Box, Button, Chip, Container, FormControl, Grid, InputLabel,
  MenuItem, Paper, Select, Tab, Tabs, Table, TableBody, TableCell,
  TableContainer, TableHead, TableRow, Typography,
} from '@mui/material';
import {
  Refresh as RefreshIcon, WarningAmber as WarningIcon,
  MonitorHeart as MonitorIcon, CheckCircle as CheckIcon,
} from '@mui/icons-material';
import securityService from '../../services/securityService';
import { useAuth } from '../../context/AuthContext';
import { useNotification } from '../../hooks/useNotification';

const SEVERITY_COLOR = { critical: 'error', warning: 'warning', info: 'info' };

const formatDateTime = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
};

const SeverityChip = ({ severity }) => (
  <Chip
    size="small"
    label={severity}
    color={SEVERITY_COLOR[severity] || 'default'}
    sx={{ textTransform: 'capitalize' }}
  />
);

const SecurityCenter = () => {
  const { user } = useAuth();
  const { showSuccess, showError } = useNotification();
  const isAdmin = user?.role === 'admin' || user?.is_superuser;
  const [tab, setTab] = useState(0);
  const [alerts, setAlerts] = useState([]);
  const [unackCount, setUnackCount] = useState(0);
  const [filters, setFilters] = useState({ severity: '', category: '', acknowledged: '' });
  const [loading, setLoading] = useState(false);
  const [monitoring, setMonitoring] = useState(null);
  const [monitoringLoading, setMonitoringLoading] = useState(false);

  const loadAlerts = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    const params = { page_size: 100 };
    if (filters.severity) params.severity = filters.severity;
    if (filters.category) params.category = filters.category;
    if (filters.acknowledged) params.acknowledged = filters.acknowledged;
    const [listResult, countResult] = await Promise.all([
      securityService.listAlerts(params),
      securityService.getUnacknowledgedCount(),
    ]);
    if (listResult.success) {
      setAlerts(listResult.data || []);
    } else if (!silent) {
      showError(
        typeof listResult.error === 'string'
          ? listResult.error
          : listResult.error?.detail || 'Failed to load security alerts',
      );
    }
    if (countResult.success) setUnackCount(countResult.data || 0);
    if (!silent) setLoading(false);
  }, [filters, showError]);

  const loadMonitoring = useCallback(async () => {
    if (!isAdmin) return;
    setMonitoringLoading(true);
    const result = await securityService.getMonitoringOverview();
    if (result.success) {
      setMonitoring(result.data);
    } else {
      showError(
        typeof result.error === 'string'
          ? result.error
          : result.error?.detail || 'Failed to load monitoring overview',
      );
    }
    setMonitoringLoading(false);
  }, [isAdmin, showError]);

  useEffect(() => {
    loadAlerts();
  }, [loadAlerts]);

  useEffect(() => {
    if (tab === 1 && isAdmin) loadMonitoring();
  }, [tab, isAdmin, loadMonitoring]);

  useEffect(() => {
    const timer = setInterval(() => {
      if (tab === 0) loadAlerts(true);
    }, 15000);
    return () => clearInterval(timer);
  }, [tab, loadAlerts]);

  const handleAcknowledge = async (alert) => {
    const result = await securityService.acknowledgeAlert(alert.id);
    if (result.success) {
      showSuccess('Alert acknowledged');
      loadAlerts();
    } else {
      showError(
        typeof result.error === 'string'
          ? result.error
          : result.error?.detail || 'Failed to acknowledge alert',
      );
    }
  };

  const refresh = () => {
    if (tab === 0) loadAlerts();
    else loadMonitoring();
  };

  return (
    <Container maxWidth="xl" sx={{ py: 3 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
        <Box>
          <Typography variant="h5" fontWeight={700}>Security Center</Typography>
          <Typography variant="body2" color="text.secondary">
            Real-time security alerts, lock activity, payment webhook failures and platform health.
          </Typography>
        </Box>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          {unackCount > 0 && (
            <Chip
              icon={<WarningIcon />}
              color="error"
              label={`${unackCount} unacknowledged`}
            />
          )}
          <Button
            startIcon={<RefreshIcon />}
            onClick={refresh}
            disabled={loading || monitoringLoading}
          >
            Refresh
          </Button>
        </Box>
      </Box>

      <Paper sx={{ p: 2, mb: 2 }}>
        <Tabs value={tab} onChange={(_, value) => setTab(value)}>
          <Tab label="Security Alerts" />
          {isAdmin && <Tab label="Monitoring & Performance" icon={<MonitorIcon />} iconPosition="start" />}
        </Tabs>
      </Paper>

      {tab === 0 && (
        <>
          <Paper sx={{ p: 2, mb: 2 }}>
            <Grid container spacing={2}>
              <Grid item xs={12} sm={4} md={3}>
                <FormControl fullWidth size="small">
                  <InputLabel>Severity</InputLabel>
                  <Select
                    value={filters.severity}
                    label="Severity"
                    onChange={(e) => setFilters({ ...filters, severity: e.target.value })}
                  >
                    <MenuItem value="">All severities</MenuItem>
                    <MenuItem value="critical">Critical</MenuItem>
                    <MenuItem value="warning">Warning</MenuItem>
                    <MenuItem value="info">Info</MenuItem>
                  </Select>
                </FormControl>
              </Grid>
              <Grid item xs={12} sm={4} md={3}>
                <FormControl fullWidth size="small">
                  <InputLabel>Category</InputLabel>
                  <Select
                    value={filters.category}
                    label="Category"
                    onChange={(e) => setFilters({ ...filters, category: e.target.value })}
                  >
                    <MenuItem value="">All categories</MenuItem>
                    {['auth', 'access', 'payment', 'lock', 'data', 'system', 'other'].map((category) => (
                      <MenuItem key={category} value={category}>{category}</MenuItem>
                    ))}
                  </Select>
                </FormControl>
              </Grid>
              <Grid item xs={12} sm={4} md={3}>
                <FormControl fullWidth size="small">
                  <InputLabel>Status</InputLabel>
                  <Select
                    value={filters.acknowledged}
                    label="Status"
                    onChange={(e) => setFilters({ ...filters, acknowledged: e.target.value })}
                  >
                    <MenuItem value="">All alerts</MenuItem>
                    <MenuItem value="false">Unacknowledged</MenuItem>
                    <MenuItem value="true">Acknowledged</MenuItem>
                  </Select>
                </FormControl>
              </Grid>
            </Grid>
          </Paper>

          <Paper sx={{ p: 2 }}>
            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Severity</TableCell>
                    <TableCell>Alert</TableCell>
                    <TableCell>Category / Source</TableCell>
                    <TableCell>Hotel</TableCell>
                    <TableCell>Created</TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell align="right">Action</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {alerts.map((alert) => (
                    <TableRow key={alert.id} hover>
                      <TableCell><SeverityChip severity={alert.severity} /></TableCell>
                      <TableCell>
                        <Typography fontWeight={600} variant="body2">{alert.title}</Typography>
                        <Typography variant="caption" color="text.secondary">
                          {alert.message}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        <Chip size="small" label={alert.category} variant="outlined" />
                        <Typography variant="caption" display="block" color="text.secondary">
                          {alert.source || '—'}
                        </Typography>
                      </TableCell>
                      <TableCell>{alert.hotel_name || 'Global / System'}</TableCell>
                      <TableCell>{formatDateTime(alert.created_at)}</TableCell>
                      <TableCell>
                        {alert.is_acknowledged ? (
                          <Chip
                            size="small"
                            color="success"
                            icon={<CheckIcon />}
                            label={`Acked by ${alert.acknowledged_by_username || 'staff'}`}
                          />
                        ) : (
                          <Chip size="small" color="warning" label="Open" />
                        )}
                      </TableCell>
                      <TableCell align="right">
                        {!alert.is_acknowledged && alert.hotel && (
                          <Button
                            size="small"
                            variant="outlined"
                            onClick={() => handleAcknowledge(alert)}
                          >
                            Acknowledge
                          </Button>
                        )}
                        {!alert.is_acknowledged && !alert.hotel && isAdmin && (
                          <Button
                            size="small"
                            variant="outlined"
                            onClick={() => handleAcknowledge(alert)}
                          >
                            Acknowledge
                          </Button>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                  {alerts.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={7}>
                        <Typography color="text.secondary">
                          {loading ? 'Loading alerts...' : 'No security alerts match these filters.'}
                        </Typography>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>
        </>
      )}

      {tab === 1 && isAdmin && (
        <Box>
          {monitoringLoading && !monitoring ? (
            <Paper sx={{ p: 3 }}><Typography>Loading monitoring data...</Typography></Paper>
          ) : monitoring ? (
            <Grid container spacing={2}>
              <Grid item xs={12} md={4}>
                <Paper sx={{ p: 2 }}>
                  <Typography variant="overline" color="text.secondary">Platform Status</Typography>
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, my: 1 }}>
                    <Chip
                      color={monitoring.status === 'healthy' ? 'success' : 'warning'}
                      label={monitoring.status}
                      sx={{ textTransform: 'uppercase', fontWeight: 700 }}
                    />
                  </Box>
                  <Typography variant="body2">Database: {monitoring.database?.ok ? 'Healthy' : 'Unavailable'} ({monitoring.database?.vendor})</Typography>
                  <Typography variant="body2">Cache: {monitoring.cache?.ok ? 'Healthy' : 'Unavailable'}</Typography>
                  <Typography variant="body2">Response time: {monitoring.response_time_ms} ms</Typography>
                  <Typography variant="body2">
                    Uptime: {Math.floor((monitoring.uptime_seconds || 0) / 3600)}h{' '}
                    {Math.floor(((monitoring.uptime_seconds || 0) % 3600) / 60)}m
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    Generated {formatDateTime(monitoring.generated_at)}
                  </Typography>
                </Paper>
              </Grid>
              <Grid item xs={12} md={8}>
                <Paper sx={{ p: 2 }}>
                  <Typography variant="overline" color="text.secondary">Usage Snapshot</Typography>
                  <Grid container spacing={1.5} sx={{ mt: 0.5 }}>
                    {Object.entries(monitoring.counts || {}).map(([key, value]) => (
                      <Grid item xs={6} sm={4} md={3} key={key}>
                        <Box sx={{ p: 1.5, borderRadius: 2, bgcolor: 'action.hover' }}>
                          <Typography variant="h5" fontWeight={700}>{value}</Typography>
                          <Typography variant="caption" color="text.secondary">
                            {key.replace(/_/g, ' ')}
                          </Typography>
                        </Box>
                      </Grid>
                    ))}
                  </Grid>
                </Paper>
              </Grid>
              <Grid item xs={12} md={5}>
                <Paper sx={{ p: 2 }}>
                  <Typography variant="overline" color="text.secondary">Security (last 24h)</Typography>
                  <Grid container spacing={1.5} sx={{ mt: 0.5 }}>
                    {[
                      ['open_alerts', 'Open alerts'],
                      ['critical_alerts_24h', 'Critical alerts'],
                      ['audit_events_24h', 'Audit events'],
                      ['security_events_24h', 'Security events'],
                      ['failed_logins_24h', 'Failed logins'],
                      ['lock_events_24h', 'Lock events'],
                    ].map(([key, label]) => (
                      <Grid item xs={6} key={key}>
                        <Box sx={{ p: 1.5, borderRadius: 2, bgcolor: 'action.hover' }}>
                          <Typography variant="h5" fontWeight={700}>
                            {monitoring.security?.[key] ?? 0}
                          </Typography>
                          <Typography variant="caption" color="text.secondary">{label}</Typography>
                        </Box>
                      </Grid>
                    ))}
                  </Grid>
                </Paper>
              </Grid>
              <Grid item xs={12} md={7}>
                <Paper sx={{ p: 2 }}>
                  <Typography variant="overline" color="text.secondary">Recent Alerts</Typography>
                  {(monitoring.security?.recent_alerts || []).length === 0 ? (
                    <Typography color="text.secondary" variant="body2">No recent alerts.</Typography>
                  ) : (
                    <Box sx={{ mt: 1 }}>
                      {(monitoring.security?.recent_alerts || []).map((alert) => (
                        <Box key={alert.id} sx={{ py: 1, borderBottom: '1px solid #eee' }}>
                          <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', flexWrap: 'wrap' }}>
                            <SeverityChip severity={alert.severity} />
                            <Typography variant="body2" fontWeight={600}>{alert.title}</Typography>
                            <Typography variant="caption" color="text.secondary">
                              {formatDateTime(alert.created_at)}
                            </Typography>
                          </Box>
                        </Box>
                      ))}
                    </Box>
                  )}
                  <Typography variant="overline" color="text.secondary" sx={{ display: 'block', mt: 2 }}>
                    Recent Events
                  </Typography>
                  {(monitoring.security?.recent_events || []).length === 0 ? (
                    <Typography color="text.secondary" variant="body2">No recent events.</Typography>
                  ) : (
                    (monitoring.security?.recent_events || []).map((event) => (
                      <Box key={event.id} sx={{ py: 0.75, borderBottom: '1px solid #f0f0f0' }}>
                        <Typography variant="body2">
                          <strong>{event.actor__username || 'system'}</strong> — {event.action_type || 'event'}
                        </Typography>
                        <Typography variant="caption" color="text.secondary">
                          {formatDateTime(event.action_time)} · {event.severity}
                        </Typography>
                      </Box>
                    ))
                  )}
                </Paper>
              </Grid>
              {monitoring.status !== 'healthy' && (
                <Grid item xs={12}>
                  <Alert severity="warning">
                    One or more platform dependencies are unavailable. Check database and cache configuration.
                  </Alert>
                </Grid>
              )}
            </Grid>
          ) : (
            <Alert severity="info">Monitoring data is not available.</Alert>
          )}
        </Box>
      )}
    </Container>
  );
};

export default SecurityCenter;
