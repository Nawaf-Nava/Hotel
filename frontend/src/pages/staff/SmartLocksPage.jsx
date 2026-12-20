/**
 * Smart Locks & Room Access management.
 * Controls electronic door locks, time-limited credentials and the lock audit trail.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Box, Button, Chip, Container, FormControl, Grid, InputLabel, MenuItem,
  Paper, Select, Tab, Tabs, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import {
  Refresh as RefreshIcon, Lock as LockIcon, LockOpen as UnlockIcon,
  Sync as SyncIcon,
} from '@mui/icons-material';
import roomAccessService from '../../services/roomAccessService';
import roomService from '../../services/roomService';
import hotelService from '../../services/hotelService';
import bookingService from '../../services/bookingService';
import { useAuth } from '../../context/AuthContext';
import { useNotification } from '../../hooks/useNotification';

const formatDateTime = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
};

const errorMessage = (error, fallback) => {
  if (!error) return fallback;
  if (typeof error === 'string') return error;
  if (typeof error === 'object') {
    return error.detail || error.status?.message || error.room?.message || JSON.stringify(error);
  }
  return String(error);
};

const STATUS_COLOR = { online: 'success', offline: 'error', maintenance: 'warning' };
const CREDENTIAL_COLOR = { active: 'success', revoked: 'default', expired: 'warning' };

const SmartLocksPage = () => {
  const { user } = useAuth();
  const { showSuccess, showError } = useNotification();
  const canManage = ['manager', 'admin'].includes(user?.role);
  const [tab, setTab] = useState(0);
  const [loading, setLoading] = useState(false);
  const [locks, setLocks] = useState([]);
  const [credentials, setCredentials] = useState([]);
  const [events, setEvents] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [hotels, setHotels] = useState([]);
  const [bookings, setBookings] = useState([]);

  const [lockForm, setLockForm] = useState({ hotel: '', room: '', name: '' });
  const [credentialForm, setCredentialForm] = useState({
    booking: '', room: '', credential_type: 'pin', label: '',
  });

  const loadCore = useCallback(async () => {
    const [locksResult, credentialsResult, eventsResult, roomsResult, hotelsResult, bookingsResult] = await Promise.all([
      roomAccessService.listLocks({ page_size: 200 }),
      roomAccessService.listCredentials({ page_size: 200 }),
      roomAccessService.listEvents({ page_size: 100 }),
      roomService.getAll({ page_size: 1000 }),
      hotelService.getAll({ page_size: 100 }),
      bookingService.getAll({ page_size: 500 }),
    ]);
    if (locksResult.success) setLocks(locksResult.data || []);
    if (credentialsResult.success) setCredentials(credentialsResult.data || []);
    if (eventsResult.success) setEvents(eventsResult.data || []);
    if (roomsResult.success) setRooms(roomsResult.data?.results || roomsResult.data || []);
    if (hotelsResult.success) setHotels(hotelsResult.data?.results || hotelsResult.data || []);
    if (bookingsResult.success) setBookings(bookingsResult.data?.results || bookingsResult.data || []);
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    await loadCore();
    setLoading(false);
  }, [loadCore]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const activeBookings = useMemo(
    () => bookings.filter((booking) => ['confirmed', 'checked_in'].includes(booking.status)),
    [bookings],
  );

  const formRooms = useMemo(
    () => rooms.filter((room) => !lockForm.hotel || String(room.hotel) === String(lockForm.hotel)),
    [rooms, lockForm.hotel],
  );

  const handleCreateLock = async (event) => {
    event.preventDefault();
    if (!lockForm.hotel || !lockForm.room) {
      showError('Select a hotel and room');
      return;
    }
    const result = await roomAccessService.createLock({
      hotel: Number(lockForm.hotel),
      room: Number(lockForm.room),
      name: lockForm.name,
      provider: 'virtual',
    });
    if (result.success) {
      showSuccess(`Smart lock ${result.data.device_id} registered`);
      setLockForm({ hotel: '', room: '', name: '' });
      refresh();
    } else {
      showError(errorMessage(result.error, 'Could not register smart lock'));
    }
  };

  const handleSync = async (lock) => {
    const result = await roomAccessService.syncLock(lock.id);
    if (result.success) {
      showSuccess(`Lock ${result.data.device_id} synced (${result.data.status})`);
      refresh();
    } else {
      showError(errorMessage(result.error, 'Sync failed'));
    }
  };

  const handleUnlock = async (lock) => {
    const result = await roomAccessService.unlockLock(lock.id);
    if (result.success) {
      showSuccess(`Unlock command sent for room ${lock.room_number}`);
      refresh();
    } else {
      showError(errorMessage(result.error, 'Unlock failed'));
    }
  };

  const handleIssue = async (event) => {
    event.preventDefault();
    if (!credentialForm.booking) {
      showError('Select an active booking');
      return;
    }
    const payload = {
      booking: Number(credentialForm.booking),
      credential_type: credentialForm.credential_type,
      label: credentialForm.label,
    };
    if (credentialForm.room) payload.room = Number(credentialForm.room);
    const result = await roomAccessService.issueCredential(payload);
    if (result.success) {
      showSuccess(`Access credential issued (${result.data.code})`);
      setCredentialForm({ booking: '', room: '', credential_type: 'pin', label: '' });
      refresh();
    } else {
      showError(errorMessage(result.error, 'Could not issue credential'));
    }
  };

  const handleRevoke = async (credential) => {
    const reason = window.prompt('Revocation reason:', 'Lost key') || '';
    const result = await roomAccessService.revokeCredential(credential.id, reason);
    if (result.success) {
      showSuccess('Credential revoked');
      refresh();
    } else {
      showError(errorMessage(result.error, 'Revocation failed'));
    }
  };

  const handleRotate = async (credential) => {
    const result = await roomAccessService.rotateCredential(credential.id);
    if (result.success) {
      showSuccess(`Credential rotated (${result.data.code})`);
      refresh();
    } else {
      showError(errorMessage(result.error, 'Rotation failed'));
    }
  };

  return (
    <Container maxWidth="xl" sx={{ py: 3 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
        <Box>
          <Typography variant="h5" fontWeight={700}>Smart Locks & Room Access</Typography>
          <Typography variant="body2" color="text.secondary">
            Electronic door lock control, time-limited guest credentials and lock event audit trail.
          </Typography>
        </Box>
        <Button startIcon={<RefreshIcon />} onClick={refresh} disabled={loading}>
          Refresh
        </Button>
      </Box>

      <Paper sx={{ p: 2, mb: 2 }}>
        <Tabs value={tab} onChange={(_, value) => setTab(value)}>
          <Tab label="Locks & Credentials" />
          <Tab label="Lock Events" />
        </Tabs>
      </Paper>

      {tab === 0 && (
        <>
          {canManage && (
            <Paper component="form" onSubmit={handleCreateLock} sx={{ p: 2, mb: 2 }}>
              <Typography variant="h6" gutterBottom>Register Smart Lock</Typography>
              <Grid container spacing={2} alignItems="center">
                <Grid item xs={12} md={3}>
                  <FormControl fullWidth size="small" required>
                    <InputLabel>Hotel</InputLabel>
                    <Select
                      value={lockForm.hotel}
                      label="Hotel"
                      onChange={(e) => setLockForm({ ...lockForm, hotel: e.target.value, room: '' })}
                    >
                      {hotels.map((hotel) => (
                        <MenuItem key={hotel.id} value={hotel.id}>{hotel.name}</MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12} md={3}>
                  <FormControl fullWidth size="small" required disabled={!lockForm.hotel}>
                    <InputLabel>Room</InputLabel>
                    <Select
                      value={lockForm.room}
                      label="Room"
                      onChange={(e) => setLockForm({ ...lockForm, room: e.target.value })}
                    >
                      {formRooms
                        .filter((room) => !locks.some((lock) => lock.room === room.id))
                        .map((room) => (
                          <MenuItem key={room.id} value={room.id}>
                            Room {room.room_number} (Floor {room.floor})
                          </MenuItem>
                        ))}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12} md={3}>
                  <TextField
                    fullWidth size="small" label="Lock name (optional)"
                    value={lockForm.name}
                    onChange={(e) => setLockForm({ ...lockForm, name: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12} md={3}>
                  <Button type="submit" variant="contained" startIcon={<LockIcon />}>
                    Register Lock
                  </Button>
                </Grid>
              </Grid>
            </Paper>
          )}

          <Paper sx={{ p: 2, mb: 2 }}>
            <Typography variant="h6" gutterBottom>Door Locks</Typography>
            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Device</TableCell>
                    <TableCell>Room / Hotel</TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell>Battery</TableCell>
                    <TableCell>Active Codes</TableCell>
                    <TableCell>Last Sync</TableCell>
                    <TableCell align="right">Actions</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {locks.map((lock) => (
                    <TableRow key={lock.id} hover>
                      <TableCell>
                        <Typography variant="body2" fontWeight={600}>{lock.name || lock.device_id}</Typography>
                        <Typography variant="caption" color="text.secondary">{lock.device_id}</Typography>
                      </TableCell>
                      <TableCell>
                        Room {lock.room_number}
                        <Typography variant="caption" display="block" color="text.secondary">
                          {lock.hotel_name}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          label={lock.status}
                          color={STATUS_COLOR[lock.status] || 'default'}
                          sx={{ textTransform: 'capitalize' }}
                        />
                      </TableCell>
                      <TableCell>{lock.battery_level != null ? `${lock.battery_level}%` : '—'}</TableCell>
                      <TableCell>{lock.active_credentials}</TableCell>
                      <TableCell>{formatDateTime(lock.last_synced_at)}</TableCell>
                      <TableCell align="right">
                        <Box sx={{ display: 'flex', gap: 1, justifyContent: 'flex-end' }}>
                          <Button
                            size="small" variant="outlined"
                            startIcon={<UnlockIcon />}
                            onClick={() => handleUnlock(lock)}
                            disabled={!lock.is_active || lock.status === 'offline'}
                          >
                            Unlock
                          </Button>
                          {canManage && (
                            <Button
                              size="small" variant="outlined"
                              startIcon={<SyncIcon />}
                              onClick={() => handleSync(lock)}
                            >
                              Sync
                            </Button>
                          )}
                        </Box>
                      </TableCell>
                    </TableRow>
                  ))}
                  {locks.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={7}>
                        <Typography color="text.secondary">No smart locks registered yet.</Typography>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>

          <Paper component="form" onSubmit={handleIssue} sx={{ p: 2, mb: 2 }}>
            <Typography variant="h6" gutterBottom>Issue Room Access Credential</Typography>
            <Grid container spacing={2} alignItems="center">
              <Grid item xs={12} md={4}>
                <FormControl fullWidth size="small" required>
                  <InputLabel>Active Booking</InputLabel>
                  <Select
                    value={credentialForm.booking}
                    label="Active Booking"
                    onChange={(e) => setCredentialForm({ ...credentialForm, booking: e.target.value })}
                  >
                    {activeBookings.map((booking) => (
                      <MenuItem key={booking.id} value={booking.id}>
                        {booking.booking_reference || `Booking #${booking.id}`}
                        {booking.guest_name ? ` — ${booking.guest_name}` : ''}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              </Grid>
              <Grid item xs={12} md={3}>
                <FormControl fullWidth size="small">
                  <InputLabel>Room (optional)</InputLabel>
                  <Select
                    value={credentialForm.room}
                    label="Room (optional)"
                    onChange={(e) => setCredentialForm({ ...credentialForm, room: e.target.value })}
                  >
                    <MenuItem value="">Default booking room</MenuItem>
                    {rooms.map((room) => (
                      <MenuItem key={room.id} value={room.id}>
                        Room {room.room_number} (Hotel #{room.hotel})
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              </Grid>
              <Grid item xs={12} md={2}>
                <FormControl fullWidth size="small">
                  <InputLabel>Type</InputLabel>
                  <Select
                    value={credentialForm.credential_type}
                    label="Type"
                    onChange={(e) => setCredentialForm({ ...credentialForm, credential_type: e.target.value })}
                  >
                    <MenuItem value="pin">PIN Code</MenuItem>
                    <MenuItem value="mobile_key">Mobile Key</MenuItem>
                    <MenuItem value="card">Key Card</MenuItem>
                  </Select>
                </FormControl>
              </Grid>
              <Grid item xs={12} md={3}>
                <TextField
                  fullWidth size="small" label="Label (optional)"
                  value={credentialForm.label}
                  onChange={(e) => setCredentialForm({ ...credentialForm, label: e.target.value })}
                />
              </Grid>
              <Grid item xs={12}>
                <Button type="submit" variant="contained">Issue Credential</Button>
              </Grid>
            </Grid>
          </Paper>

          <Paper sx={{ p: 2 }}>
            <Typography variant="h6" gutterBottom>Room Access Credentials</Typography>
            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Code</TableCell>
                    <TableCell>Booking / Guest</TableCell>
                    <TableCell>Room</TableCell>
                    <TableCell>Type</TableCell>
                    <TableCell>Validity</TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell align="right">Actions</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {credentials.map((credential) => (
                    <TableRow key={credential.id} hover>
                      <TableCell>
                        <Typography variant="body2" fontWeight={700} sx={{ fontFamily: 'monospace' }}>
                          {credential.code}
                        </Typography>
                        <Typography variant="caption" color="text.secondary">
                          {credential.label}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        {credential.booking_reference}
                        <Typography variant="caption" display="block" color="text.secondary">
                          {credential.guest_name || '—'}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        Room {credential.room_number}
                        <Typography variant="caption" display="block" color="text.secondary">
                          {credential.hotel_name}
                        </Typography>
                      </TableCell>
                      <TableCell>{credential.credential_type}</TableCell>
                      <TableCell>
                        <Typography variant="caption" display="block">
                          {formatDateTime(credential.valid_from)}
                        </Typography>
                        <Typography variant="caption" display="block" color="text.secondary">
                          → {formatDateTime(credential.valid_until)}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          label={credential.status}
                          color={CREDENTIAL_COLOR[credential.status] || 'default'}
                        />
                      </TableCell>
                      <TableCell align="right">
                        {credential.status === 'active' && (
                          <Box sx={{ display: 'flex', gap: 1, justifyContent: 'flex-end' }}>
                            <Button size="small" variant="outlined" onClick={() => handleRotate(credential)}>
                              Rotate
                            </Button>
                            <Button
                              size="small" variant="outlined" color="error"
                              onClick={() => handleRevoke(credential)}
                            >
                              Revoke
                            </Button>
                          </Box>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                  {credentials.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={7}>
                        <Typography color="text.secondary">No access credentials issued yet.</Typography>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>
        </>
      )}

      {tab === 1 && (
        <Paper sx={{ p: 2 }}>
          <Typography variant="h6" gutterBottom>Lock Event Audit Trail</Typography>
          <TableContainer>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Time</TableCell>
                  <TableCell>Lock</TableCell>
                  <TableCell>Room</TableCell>
                  <TableCell>Event</TableCell>
                  <TableCell>Source</TableCell>
                  <TableCell>Success</TableCell>
                  <TableCell>Actor</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {events.map((event) => (
                  <TableRow key={event.id} hover>
                    <TableCell>{formatDateTime(event.occurred_at)}</TableCell>
                    <TableCell>{event.lock_device_id}</TableCell>
                    <TableCell>{event.room_number || '—'}</TableCell>
                    <TableCell>
                      <Chip
                        size="small"
                        label={event.event_type}
                        color={['tamper', 'access_denied'].includes(event.event_type) ? 'error' : 'default'}
                      />
                    </TableCell>
                    <TableCell>{event.source}</TableCell>
                    <TableCell>
                      <Chip
                        size="small"
                        label={event.success ? 'Yes' : 'No'}
                        color={event.success ? 'success' : 'error'}
                      />
                    </TableCell>
                    <TableCell>{event.actor_name || 'system'}</TableCell>
                  </TableRow>
                ))}
                {events.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={7}>
                      <Typography color="text.secondary">No lock events recorded yet.</Typography>
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </TableContainer>
        </Paper>
      )}
    </Container>
  );
};

export default SmartLocksPage;
