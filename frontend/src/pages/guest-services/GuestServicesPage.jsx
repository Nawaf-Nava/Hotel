/**
 * Guest Extra Services page.
 * Guests request services against their bookings; staff manage the lifecycle.
 */

import { useCallback, useEffect, useState } from 'react';
import {
  Box, Button, Chip, Container, FormControl, Grid, InputLabel, MenuItem,
  Paper, Select, Table, TableBody, TableCell, TableContainer, TableHead,
  TableRow, TextField, Typography,
} from '@mui/material';
import { Refresh as RefreshIcon, Add as AddIcon } from '@mui/icons-material';
import Hero from '../../components/landing/Hero';
import guestServiceService from '../../services/guestServiceService';
import bookingService from '../../services/bookingService';
import hotelService from '../../services/hotelService';
import { useAuth } from '../../context/AuthContext';
import { useNotification } from '../../hooks/useNotification';

const NEXT_STATUSES = {
  requested: ['approved', 'rejected', 'cancelled'],
  approved: ['scheduled', 'assigned', 'in_progress', 'cancelled'],
  scheduled: ['assigned', 'in_progress', 'cancelled'],
  assigned: ['in_progress', 'cancelled'],
  in_progress: ['completed', 'cancelled'],
  completed: [],
  cancelled: [],
  rejected: [],
};

const GuestServicesPage = () => {
  const { user } = useAuth();
  const { showSuccess, showError } = useNotification();
  const isStaff = ['staff', 'manager', 'admin'].includes(user?.role);

  const [requests, setRequests] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [services, setServices] = useState([]);
  const [hotels, setHotels] = useState([]);
  const [loading, setLoading] = useState(false);
  const [statusFilter, setStatusFilter] = useState('');
  const [form, setForm] = useState({
    hotel: '', booking: '', service: '', quantity: 1, persons: 1, days: 1,
    scheduled_for: '', location: '', notes: '',
  });
  const [actionNotes, setActionNotes] = useState({});

  const loadRequests = useCallback(async () => {
    setLoading(true);
    const params = {};
    if (statusFilter) params.status = statusFilter;
    const result = await guestServiceService.getRequests(params);
    if (result.success) setRequests(result.data || []);
    else showError(typeof result.error === 'string' ? result.error : 'Failed to load requests');
    setLoading(false);
  }, [statusFilter, showError]);

  useEffect(() => {
    loadRequests();
    guestServiceService.getAvailableServices().then((result) => {
      if (result.success) setServices(Array.isArray(result.data) ? result.data : []);
    });
    bookingService.getAll().then((result) => {
      if (result.success) setBookings(result.data.results || result.data || []);
    });
    if (isStaff) {
      hotelService.getAll().then((result) => {
        if (result.success) setHotels(result.data.results || result.data || []);
      });
    }
  }, [isStaff, loadRequests]);

  const handleCreate = async (event) => {
    event.preventDefault();
    const payload = {
      quantity: Number(form.quantity || 1),
      persons: Number(form.persons || 1),
      days: Number(form.days || 1),
      notes: form.notes,
      location: form.location,
    };
    if (form.booking) payload.booking = Number(form.booking);
    if (form.service) payload.service = Number(form.service);
    if (form.hotel) payload.hotel = Number(form.hotel);
    if (form.scheduled_for) payload.scheduled_for = new Date(form.scheduled_for).toISOString();
    const result = await guestServiceService.createRequest(payload);
    if (result.success) {
      showSuccess(`Request ${result.data.request_reference} created`);
      setForm({
        hotel: '', booking: '', service: '', quantity: 1, persons: 1, days: 1,
        scheduled_for: '', location: '', notes: '',
      });
      loadRequests();
    } else {
      showError(typeof result.error === 'string' ? result.error : JSON.stringify(result.error));
    }
  };

  const handleStatus = async (request, status) => {
    const notes = actionNotes[request.id] || '';
    const result = await guestServiceService.updateStatus(request.id, status, notes);
    if (result.success) {
      showSuccess(`Request ${request.request_reference} -> ${status}`);
      setActionNotes((prev) => ({ ...prev, [request.id]: '' }));
      loadRequests();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Status update failed');
    }
  };

  const handleCancel = async (request) => {
    const result = await guestServiceService.cancel(request.id);
    if (result.success) {
      showSuccess('Request cancelled');
      loadRequests();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Cancel failed');
    }
  };

  const handleAssign = async (request) => {
    const staffId = window.prompt('Staff user ID to assign:');
    if (!staffId) return;
    const result = await guestServiceService.assign(request.id, Number(staffId));
    if (result.success) {
      showSuccess('Request assigned');
      loadRequests();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Assign failed');
    }
  };

  const handleCharge = async (request) => {
    const result = await guestServiceService.chargeToBooking(request.id);
    if (result.success) {
      showSuccess('Charged to booking');
      loadRequests();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Charge failed');
    }
  };

  const selectedBooking = bookings.find((b) => String(b.id) === String(form.booking));
  const visibleServices = isStaff
    ? services
    : services.filter((s) => !selectedBooking || String(s.hotel) === String(selectedBooking.hotel));

  return (
    <>
      {!isStaff && <Hero initialCollapsed hideBottomNav />}
      <Container maxWidth="xl" sx={{ py: 3 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 2 }}>
        <Box>
          <Typography variant="h5" fontWeight={700}>Guest Extra Services</Typography>
          <Typography variant="body2" color="text.secondary">
            Airport transfers, breakfast, spa access, late check-out and special requests.
          </Typography>
        </Box>
        <Button startIcon={<RefreshIcon />} onClick={loadRequests} disabled={loading}>
          Refresh
        </Button>
      </Box>

      <Paper component="form" onSubmit={handleCreate} sx={{ p: 2, mb: 2 }}>
        <Typography variant="h6" gutterBottom>New Service Request</Typography>
        <Grid container spacing={2}>
          {isStaff && (
            <Grid item xs={12} md={3}>
              <FormControl fullWidth size="small">
                <InputLabel>Hotel (optional)</InputLabel>
                <Select
                  value={form.hotel} label="Hotel (optional)"
                  onChange={(e) => setForm({ ...form, hotel: e.target.value })}
                >
                  <MenuItem value="">Auto from booking/service</MenuItem>
                  {hotels.map((hotel) => (
                    <MenuItem key={hotel.id} value={hotel.id}>{hotel.name}</MenuItem>
                  ))}
                </Select>
              </FormControl>
            </Grid>
          )}
          <Grid item xs={12} md={3}>
            <FormControl fullWidth size="small" required={!isStaff}>
              <InputLabel>Booking</InputLabel>
              <Select
                value={form.booking} label="Booking"
                onChange={(e) => setForm({ ...form, booking: e.target.value })}
              >
                <MenuItem value="">{isStaff ? 'No linked booking' : 'Select your active booking'}</MenuItem>
                {(isStaff ? bookings : bookings.filter((b) => ['confirmed', 'checked_in'].includes(b.status))).map((booking) => (
                  <MenuItem key={booking.id} value={booking.id}>
                    {booking.booking_reference || `Booking #${booking.id}`}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          </Grid>
          <Grid item xs={12} md={3}>
            <FormControl fullWidth size="small" required={!isStaff}>
              <InputLabel>Service</InputLabel>
              <Select
                value={form.service} label="Service"
                onChange={(e) => setForm({ ...form, service: e.target.value })}
              >
                <MenuItem value="">Special request / custom</MenuItem>
                {visibleServices.map((service) => (
                  <MenuItem key={service.id} value={service.id}>
                    {service.name} — £{service.price} ({service.hotel_name || 'Hotel'})
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          </Grid>
          <Grid item xs={6} md={1}>
            <TextField
              fullWidth size="small" type="number" label="Qty"
              inputProps={{ min: 1, max: 100 }}
              value={form.quantity}
              onChange={(e) => setForm({ ...form, quantity: e.target.value })}
            />
          </Grid>
          <Grid item xs={6} md={1}>
            <TextField
              fullWidth size="small" type="number" label="Persons"
              inputProps={{ min: 1, max: 100 }}
              value={form.persons}
              onChange={(e) => setForm({ ...form, persons: e.target.value })}
            />
          </Grid>
          <Grid item xs={6} md={1}>
            <TextField
              fullWidth size="small" type="number" label="Days"
              inputProps={{ min: 1, max: 365 }}
              value={form.days}
              onChange={(e) => setForm({ ...form, days: e.target.value })}
            />
          </Grid>
          <Grid item xs={12} md={3}>
            <TextField
              fullWidth size="small" type="datetime-local" label="Scheduled For"
              InputLabelProps={{ shrink: true }}
              value={form.scheduled_for}
              onChange={(e) => setForm({ ...form, scheduled_for: e.target.value })}
            />
          </Grid>
          <Grid item xs={12} md={4}>
            <TextField
              fullWidth size="small" label="Location"
              value={form.location}
              onChange={(e) => setForm({ ...form, location: e.target.value })}
            />
          </Grid>
          <Grid item xs={12} md={5}>
            <TextField
              fullWidth size="small" label="Notes"
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
            />
          </Grid>
          <Grid item xs={12} md={3}>
            <Button type="submit" variant="contained" startIcon={<AddIcon />}>Request Service</Button>
          </Grid>
        </Grid>
      </Paper>

      <Paper sx={{ p: 2 }}>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
          <Typography variant="h6">Requests</Typography>
          {isStaff && (
            <FormControl size="small" sx={{ minWidth: 180 }}>
              <InputLabel>Status Filter</InputLabel>
              <Select
                value={statusFilter} label="Status Filter"
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <MenuItem value="">All</MenuItem>
                {['requested', 'approved', 'scheduled', 'assigned', 'in_progress', 'completed', 'cancelled', 'rejected'].map((status) => (
                  <MenuItem key={status} value={status}>{status}</MenuItem>
                ))}
              </Select>
            </FormControl>
          )}
        </Box>
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Reference</TableCell>
                <TableCell>Service</TableCell>
                <TableCell>Guest / Booking</TableCell>
                <TableCell>Qty × Persons × Days</TableCell>
                <TableCell>Total</TableCell>
                <TableCell>Status</TableCell>
                <TableCell>Payment</TableCell>
                <TableCell>Assigned</TableCell>
                {isStaff && <TableCell>Actions</TableCell>}
              </TableRow>
            </TableHead>
            <TableBody>
              {requests.map((request) => (
                <TableRow key={request.id}>
                  <TableCell>{request.request_reference}</TableCell>
                  <TableCell>
                    {request.service_name}
                    <Typography variant="caption" display="block" color="text.secondary">
                      {request.service_type}
                    </Typography>
                  </TableCell>
                  <TableCell>
                    {request.guest_name || '—'}
                    <Typography variant="caption" display="block" color="text.secondary">
                      {request.booking_reference || '—'}
                    </Typography>
                  </TableCell>
                  <TableCell>
                    {request.quantity} × {request.persons} × {request.days}
                  </TableCell>
                  <TableCell>£{request.total_price}</TableCell>
                  <TableCell><Chip size="small" label={request.status} /></TableCell>
                  <TableCell>
                    <Chip
                      size="small"
                      label={request.payment_status}
                      color={request.payment_status === 'paid' ? 'success' : 'default'}
                    />
                  </TableCell>
                  <TableCell>{request.assigned_staff_name || '—'}</TableCell>
                  {isStaff && (
                    <TableCell>
                      <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1, minWidth: 190 }}>
                        <TextField
                          size="small" placeholder="Notes"
                          value={actionNotes[request.id] || ''}
                          onChange={(e) => setActionNotes((prev) => ({ ...prev, [request.id]: e.target.value }))}
                        />
                        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
                          {(NEXT_STATUSES[request.status] || []).map((next) => (
                            <Button
                              key={next} size="small" variant="outlined"
                              onClick={() => handleStatus(request, next)}
                            >
                              {next}
                            </Button>
                          ))}
                          {['requested', 'approved', 'scheduled'].includes(request.status) && (
                            <Button size="small" variant="outlined" onClick={() => handleAssign(request)}>
                              assign
                            </Button>
                          )}
                          {request.payment_status === 'unpaid' && Number(request.total_price) > 0 && request.booking && (
                            <Button size="small" variant="contained" onClick={() => handleCharge(request)}>
                              charge
                            </Button>
                          )}
                        </Box>
                      </Box>
                    </TableCell>
                  )}
                </TableRow>
              ))}
              {requests.length === 0 && (
                <TableRow>
                  <TableCell colSpan={isStaff ? 9 : 8}>
                    <Typography color="text.secondary">No service requests found.</Typography>
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
        {!isStaff && requests.some((r) => r.status === 'requested') && (
          <Box sx={{ mt: 2 }}>
            <Typography variant="body2" color="text.secondary" gutterBottom>
              Cancel a pending request:
            </Typography>
            {requests.filter((r) => r.status === 'requested' && r.payment_status === 'unpaid').map((request) => (
              <Button
                key={request.id} size="small" color="error" sx={{ mr: 1 }}
                onClick={() => handleCancel(request)}
              >
                Cancel {request.request_reference}
              </Button>
            ))}
          </Box>
        )}
      </Paper>
      </Container>
    </>
  );
};

export default GuestServicesPage;
