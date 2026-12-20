/**
 * Guest Extra Services page.
 * Guests request services, book facilities (jacuzzi, transport, tours...) and
 * place laundry orders; staff manage the lifecycle and room charges.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Box, Button, Checkbox, Chip, Container, FormControl, FormControlLabel,
  Grid, IconButton, InputLabel, MenuItem, Paper, Select, Tab, Tabs,
  Table, TableBody, TableCell, TableContainer, TableHead, TableRow,
  TextField, Typography,
} from '@mui/material';
import {
  Refresh as RefreshIcon, Add as AddIcon, Delete as DeleteIcon,
} from '@mui/icons-material';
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

const FACILITY_TYPES = [
  'jacuzzi', 'pool', 'sauna', 'spa', 'gym', 'tennis', 'entertainment',
  'transport', 'tour', 'other',
];

const LAUNDRY_NEXT = {
  requested: ['picked_up'],
  picked_up: ['processing'],
  processing: ['ready'],
  ready: ['delivered'],
  delivered: [],
  cancelled: [],
};

const ACTIVE_BOOKING_STATUSES = ['confirmed', 'checked_in'];

const formatDateTime = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
};

const toIso = (value) => (value ? new Date(value).toISOString() : null);

const errorText = (error, fallback) => {
  if (!error) return fallback;
  if (typeof error === 'string') return error;
  if (typeof error === 'object') {
    return error.detail || error.status?.message || error.message || JSON.stringify(error);
  }
  return fallback;
};

const GuestServicesPage = () => {
  const { user } = useAuth();
  const { showSuccess, showError } = useNotification();
  const isStaff = ['staff', 'manager', 'admin'].includes(user?.role);
  const canManage = ['manager', 'admin'].includes(user?.role);

  const [tab, setTab] = useState(0);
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

  // Facilities state
  const [facilities, setFacilities] = useState([]);
  const [facilityBookings, setFacilityBookings] = useState([]);
  const [facilityForm, setFacilityForm] = useState({
    facility: '', booking: '', start_time: '', end_time: '',
    participants: 1, notes: '',
  });
  const [facilityAdminForm, setFacilityAdminForm] = useState({
    hotel: '', name: '', facility_type: 'jacuzzi', description: '',
    location: '', capacity: 1, price: '', currency: 'GBP',
    pricing_type: 'per_person', duration_minutes: 60,
  });

  // Laundry state
  const [laundryPrices, setLaundryPrices] = useState([]);
  const [laundryOrders, setLaundryOrders] = useState([]);
  const [laundryForm, setLaundryForm] = useState({
    hotel: '', booking: '', pickup_at: '', delivery_at: '', express: false,
    notes: '', items: [{ item: '', quantity: 1 }],
  });
  const [laundryPriceForm, setLaundryPriceForm] = useState({
    hotel: '', name: '', item_type: '', price: '', currency: 'GBP',
  });

  const activeBookings = useMemo(
    () => bookings.filter((b) => ACTIVE_BOOKING_STATUSES.includes(b.status)),
    [bookings],
  );

  const loadRequests = useCallback(async () => {
    setLoading(true);
    const params = {};
    if (statusFilter) params.status = statusFilter;
    const result = await guestServiceService.getRequests(params);
    if (result.success) setRequests(result.data || []);
    else showError(errorText(result.error, 'Failed to load requests'));
    setLoading(false);
  }, [statusFilter, showError]);

  const loadFacilities = useCallback(async () => {
    const [facilitiesResult, facilityBookingsResult] = await Promise.all([
      guestServiceService.listFacilities({ page_size: 200 }),
      guestServiceService.listFacilityBookings({ page_size: 200 }),
    ]);
    if (facilitiesResult.success) setFacilities(facilitiesResult.data || []);
    if (facilityBookingsResult.success) setFacilityBookings(facilityBookingsResult.data || []);
  }, []);

  const loadLaundry = useCallback(async () => {
    const [pricesResult, ordersResult] = await Promise.all([
      guestServiceService.listLaundryPrices({ page_size: 200 }),
      guestServiceService.listLaundryOrders({ page_size: 200 }),
    ]);
    if (pricesResult.success) setLaundryPrices(pricesResult.data || []);
    if (ordersResult.success) setLaundryOrders(ordersResult.data || []);
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    await Promise.all([loadRequests(), loadFacilities(), loadLaundry()]);
    setLoading(false);
  }, [loadRequests, loadFacilities, loadLaundry]);

  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  useEffect(() => {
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
  }, [isStaff]);

  useEffect(() => {
    loadFacilities();
    loadLaundry();
  }, [loadFacilities, loadLaundry]);

  // ===================== Service Requests =====================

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
    if (form.scheduled_for) payload.scheduled_for = toIso(form.scheduled_for);
    const result = await guestServiceService.createRequest(payload);
    if (result.success) {
      showSuccess(`Request ${result.data.request_reference} created`);
      setForm({
        hotel: '', booking: '', service: '', quantity: 1, persons: 1, days: 1,
        scheduled_for: '', location: '', notes: '',
      });
      loadRequests();
    } else {
      showError(errorText(result.error, 'Failed to create service request'));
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
      showError(errorText(result.error, 'Status update failed'));
    }
  };

  const handleCancel = async (request) => {
    const result = await guestServiceService.cancel(request.id);
    if (result.success) {
      showSuccess('Request cancelled');
      loadRequests();
    } else {
      showError(errorText(result.error, 'Cancel failed'));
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
      showError(errorText(result.error, 'Assign failed'));
    }
  };

  const handleCharge = async (request) => {
    const result = await guestServiceService.chargeToBooking(request.id);
    if (result.success) {
      showSuccess('Charged to booking');
      loadRequests();
    } else {
      showError(errorText(result.error, 'Charge failed'));
    }
  };

  // ===================== Facilities =====================

  const handleCreateFacilityBooking = async (event) => {
    event.preventDefault();
    if (!facilityForm.facility) {
      showError('Select a facility');
      return;
    }
    if (!facilityForm.start_time) {
      showError('Select a start time');
      return;
    }
    const payload = {
      facility: Number(facilityForm.facility),
      start_time: toIso(facilityForm.start_time),
      participants: Number(facilityForm.participants || 1),
      notes: facilityForm.notes,
    };
    if (facilityForm.booking) payload.booking = Number(facilityForm.booking);
    if (facilityForm.end_time) payload.end_time = toIso(facilityForm.end_time);
    const result = await guestServiceService.createFacilityBooking(payload);
    if (result.success) {
      showSuccess(`Facility booking ${result.data.booking_reference} created`);
      setFacilityForm({ facility: '', booking: '', start_time: '', end_time: '', participants: 1, notes: '' });
      loadFacilities();
    } else {
      showError(errorText(result.error, 'Could not book facility'));
    }
  };

  const handleFacilityAction = async (facilityBooking, action) => {
    const payload = action === 'cancel'
      ? { reason: window.prompt('Cancellation reason:', '') || '' }
      : {};
    const result = await guestServiceService.facilityBookingAction(facilityBooking.id, action, payload);
    if (result.success) {
      showSuccess(`Facility booking ${facilityBooking.booking_reference} -> ${action}`);
      loadFacilities();
    } else {
      showError(errorText(result.error, `Facility ${action} failed`));
    }
  };

  const handleCreateFacility = async (event) => {
    event.preventDefault();
    if (!facilityAdminForm.hotel) {
      showError('Select a hotel');
      return;
    }
    const payload = {
      hotel: Number(facilityAdminForm.hotel),
      name: facilityAdminForm.name,
      facility_type: facilityAdminForm.facility_type,
      description: facilityAdminForm.description,
      location: facilityAdminForm.location,
      capacity: Number(facilityAdminForm.capacity || 1),
      price: facilityAdminForm.price,
      currency: facilityAdminForm.currency || 'GBP',
      pricing_type: facilityAdminForm.pricing_type,
      duration_minutes: Number(facilityAdminForm.duration_minutes || 60),
      is_active: true,
    };
    const result = await guestServiceService.createFacility(payload);
    if (result.success) {
      showSuccess(`Facility ${result.data.name} created`);
      setFacilityAdminForm({
        hotel: '', name: '', facility_type: 'jacuzzi', description: '',
        location: '', capacity: 1, price: '', currency: 'GBP',
        pricing_type: 'per_person', duration_minutes: 60,
      });
      loadFacilities();
    } else {
      showError(errorText(result.error, 'Could not create facility'));
    }
  };

  const handleDeleteFacility = async (facility) => {
    if (!window.confirm(`Delete facility "${facility.name}"?`)) return;
    const result = await guestServiceService.deleteFacility(facility.id);
    if (result.success) {
      showSuccess('Facility deleted');
      loadFacilities();
    } else {
      showError(errorText(result.error, 'Could not delete facility'));
    }
  };

  // ===================== Laundry =====================

  const updateLaundryItem = (index, field, value) => {
    setLaundryForm((prev) => ({
      ...prev,
      items: prev.items.map((item, i) => (i === index ? { ...item, [field]: value } : item)),
    }));
  };

  const addLaundryItem = () => {
    setLaundryForm((prev) => ({
      ...prev,
      items: [...prev.items, { item: '', quantity: 1 }],
    }));
  };

  const removeLaundryItem = (index) => {
    setLaundryForm((prev) => ({
      ...prev,
      items: prev.items.length > 1 ? prev.items.filter((_, i) => i !== index) : prev.items,
    }));
  };

  const handleCreateLaundryOrder = async (event) => {
    event.preventDefault();
    const items = laundryForm.items
      .filter((entry) => entry.item)
      .map((entry) => ({ item: Number(entry.item), quantity: Number(entry.quantity || 1) }));
    if (items.length === 0) {
      showError('Add at least one laundry item');
      return;
    }
    if (!laundryForm.pickup_at || !laundryForm.delivery_at) {
      showError('Pickup and delivery times are required');
      return;
    }
    const payload = {
      pickup_at: toIso(laundryForm.pickup_at),
      delivery_at: toIso(laundryForm.delivery_at),
      express: laundryForm.express,
      notes: laundryForm.notes,
      items,
    };
    if (laundryForm.booking) payload.booking = Number(laundryForm.booking);
    if (laundryForm.hotel) payload.hotel = Number(laundryForm.hotel);
    const result = await guestServiceService.createLaundryOrder(payload);
    if (result.success) {
      showSuccess(`Laundry order ${result.data.request_reference} created`);
      setLaundryForm({
        hotel: '', booking: '', pickup_at: '', delivery_at: '', express: false,
        notes: '', items: [{ item: '', quantity: 1 }],
      });
      loadLaundry();
    } else {
      showError(errorText(result.error, 'Could not place laundry order'));
    }
  };

  const handleLaundryStatus = async (order, status) => {
    const result = await guestServiceService.laundryOrderAction(
      order.id, 'update_status', { status },
    );
    if (result.success) {
      showSuccess(`Laundry ${order.request_reference} -> ${status}`);
      loadLaundry();
    } else {
      showError(errorText(result.error, 'Laundry status update failed'));
    }
  };

  const handleLaundryAction = async (order, action) => {
    const payload = action === 'cancel'
      ? { reason: window.prompt('Cancellation reason:', '') || '' }
      : {};
    const result = await guestServiceService.laundryOrderAction(order.id, action, payload);
    if (result.success) {
      showSuccess(action === 'cancel'
        ? 'Laundry order cancelled'
        : 'Laundry order charged to room');
      loadLaundry();
    } else {
      showError(errorText(result.error, 'Laundry action failed'));
    }
  };

  const handleCreateLaundryPrice = async (event) => {
    event.preventDefault();
    if (!laundryPriceForm.hotel) {
      showError('Select a hotel');
      return;
    }
    const result = await guestServiceService.createLaundryPrice({
      hotel: Number(laundryPriceForm.hotel),
      name: laundryPriceForm.name,
      item_type: laundryPriceForm.item_type,
      price: laundryPriceForm.price,
      currency: laundryPriceForm.currency || 'GBP',
      is_active: true,
    });
    if (result.success) {
      showSuccess(`Laundry price ${result.data.name} created`);
      setLaundryPriceForm({ hotel: '', name: '', item_type: '', price: '', currency: 'GBP' });
      loadLaundry();
    } else {
      showError(errorText(result.error, 'Could not create laundry price'));
    }
  };

  const handleDeleteLaundryPrice = async (priceItem) => {
    if (!window.confirm(`Delete laundry item "${priceItem.name}"?`)) return;
    const result = await guestServiceService.deleteLaundryPrice(priceItem.id);
    if (result.success) {
      showSuccess('Laundry price deleted');
      loadLaundry();
    } else {
      showError(errorText(result.error, 'Could not delete laundry price'));
    }
  };

  const selectedBooking = bookings.find((b) => String(b.id) === String(form.booking));
  const visibleServices = isStaff
    ? services
    : services.filter((s) => !selectedBooking || String(s.hotel) === String(selectedBooking.hotel));

  const facilityBookingForm = bookings.find((b) => String(b.id) === String(facilityForm.booking));
  const visibleFacilities = isStaff
    ? facilities
    : facilities.filter((f) => !facilityBookingForm || String(f.hotel) === String(facilityBookingForm.hotel));

  const laundryBookingForm = bookings.find((b) => String(b.id) === String(laundryForm.booking));
  const laundryHotelId = laundryForm.booking
    ? laundryBookingForm?.hotel
    : laundryForm.hotel;
  const visibleLaundryPrices = laundryPrices.filter(
    (p) => !laundryHotelId || String(p.hotel) === String(laundryHotelId),
  );

  return (
    <>
      {!isStaff && <Hero initialCollapsed hideBottomNav />}
      <Container maxWidth="xl" sx={{ py: 3 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
        <Box>
          <Typography variant="h5" fontWeight={700}>Guest Extra Services</Typography>
          <Typography variant="body2" color="text.secondary">
            Requests, facilities (jacuzzi, spa, transport, tours) and laundry services.
          </Typography>
        </Box>
        <Button startIcon={<RefreshIcon />} onClick={refresh} disabled={loading}>
          Refresh
        </Button>
      </Box>

      <Paper sx={{ p: 2, mb: 2 }}>
        <Tabs value={tab} onChange={(_, value) => setTab(value)}>
          <Tab label="Service Requests" />
          <Tab label="Facilities" />
          <Tab label="Laundry" />
        </Tabs>
      </Paper>

      {/* ===================== Tab 0: Service Requests ===================== */}
      {tab === 0 && (
        <>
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
                    {(isStaff ? bookings : activeBookings).map((booking) => (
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
        </>
      )}

      {/* ===================== Tab 1: Facilities ===================== */}
      {tab === 1 && (
        <>
          <Paper component="form" onSubmit={handleCreateFacilityBooking} sx={{ p: 2, mb: 2 }}>
            <Typography variant="h6" gutterBottom>Book a Facility</Typography>
            <Grid container spacing={2} alignItems="center">
              <Grid item xs={12} md={3}>
                <FormControl fullWidth size="small" required>
                  <InputLabel>Booking</InputLabel>
                  <Select
                    value={facilityForm.booking} label="Booking"
                    onChange={(e) => setFacilityForm({ ...facilityForm, booking: e.target.value, facility: '' })}
                  >
                    <MenuItem value="">
                      {isStaff ? 'No linked booking' : 'Select your active booking'}
                    </MenuItem>
                    {(isStaff ? bookings : activeBookings).map((booking) => (
                      <MenuItem key={booking.id} value={booking.id}>
                        {booking.booking_reference || `Booking #${booking.id}`}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              </Grid>
              <Grid item xs={12} md={3}>
                <FormControl fullWidth size="small" required>
                  <InputLabel>Facility</InputLabel>
                  <Select
                    value={facilityForm.facility} label="Facility"
                    onChange={(e) => setFacilityForm({ ...facilityForm, facility: e.target.value })}
                  >
                    <MenuItem value="">Select facility</MenuItem>
                    {visibleFacilities.map((facility) => (
                      <MenuItem key={facility.id} value={facility.id}>
                        {facility.name} — £{facility.price} ({facility.facility_type})
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              </Grid>
              <Grid item xs={12} md={2}>
                <TextField
                  fullWidth size="small" type="datetime-local" required
                  label="Start" InputLabelProps={{ shrink: true }}
                  value={facilityForm.start_time}
                  onChange={(e) => setFacilityForm({ ...facilityForm, start_time: e.target.value })}
                />
              </Grid>
              <Grid item xs={12} md={2}>
                <TextField
                  fullWidth size="small" type="datetime-local"
                  label="End (optional)" InputLabelProps={{ shrink: true }}
                  value={facilityForm.end_time}
                  onChange={(e) => setFacilityForm({ ...facilityForm, end_time: e.target.value })}
                />
              </Grid>
              <Grid item xs={6} md={1}>
                <TextField
                  fullWidth size="small" type="number" label="People"
                  inputProps={{ min: 1, max: 100 }}
                  value={facilityForm.participants}
                  onChange={(e) => setFacilityForm({ ...facilityForm, participants: e.target.value })}
                />
              </Grid>
              <Grid item xs={6} md={1}>
                <Button type="submit" variant="contained">Book</Button>
              </Grid>
              <Grid item xs={12}>
                <TextField
                  fullWidth size="small" label="Notes"
                  value={facilityForm.notes}
                  onChange={(e) => setFacilityForm({ ...facilityForm, notes: e.target.value })}
                />
              </Grid>
            </Grid>
          </Paper>

          <Paper sx={{ p: 2, mb: 2 }}>
            <Typography variant="h6" gutterBottom>Facility Bookings</Typography>
            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Reference</TableCell>
                    <TableCell>Facility</TableCell>
                    <TableCell>Guest / Booking</TableCell>
                    <TableCell>Time</TableCell>
                    <TableCell>Participants</TableCell>
                    <TableCell>Total</TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell>Payment</TableCell>
                    <TableCell align="right">Actions</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {facilityBookings.map((facilityBooking) => (
                    <TableRow key={facilityBooking.id} hover>
                      <TableCell>{facilityBooking.booking_reference}</TableCell>
                      <TableCell>
                        {facilityBooking.facility_name}
                        <Typography variant="caption" display="block" color="text.secondary">
                          {facilityBooking.facility_type}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        {facilityBooking.guest_name || '—'}
                        <Typography variant="caption" display="block" color="text.secondary">
                          {facilityBooking.booking_reference || '—'}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        {formatDateTime(facilityBooking.start_time)}
                        <Typography variant="caption" display="block" color="text.secondary">
                          → {formatDateTime(facilityBooking.end_time)}
                        </Typography>
                      </TableCell>
                      <TableCell>{facilityBooking.participants}</TableCell>
                      <TableCell>£{facilityBooking.total_price}</TableCell>
                      <TableCell><Chip size="small" label={facilityBooking.status} /></TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          label={facilityBooking.payment_status}
                          color={facilityBooking.payment_status === 'paid' ? 'success' : 'default'}
                        />
                      </TableCell>
                      <TableCell align="right">
                        <Box sx={{ display: 'flex', gap: 0.5, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                          {isStaff && facilityBooking.status === 'pending' && (
                            <Button size="small" variant="outlined" onClick={() => handleFacilityAction(facilityBooking, 'confirm')}>
                              confirm
                            </Button>
                          )}
                          {isStaff && facilityBooking.status === 'confirmed' && (
                            <Button size="small" variant="contained" onClick={() => handleFacilityAction(facilityBooking, 'complete')}>
                              complete
                            </Button>
                          )}
                          {isStaff && ['pending', 'confirmed'].includes(facilityBooking.status) && (
                            <Button size="small" variant="outlined" onClick={() => handleFacilityAction(facilityBooking, 'no_show')}>
                              no_show
                            </Button>
                          )}
                          {isStaff && facilityBooking.payment_status === 'unpaid'
                            && facilityBooking.booking && Number(facilityBooking.total_price) > 0
                            && ['pending', 'confirmed'].includes(facilityBooking.status) && (
                            <Button size="small" variant="contained" onClick={() => handleFacilityAction(facilityBooking, 'charge_to_booking')}>
                              charge
                            </Button>
                          )}
                          {['pending', 'confirmed'].includes(facilityBooking.status)
                            && (isStaff || facilityBooking.payment_status === 'unpaid') && (
                            <Button size="small" color="error" variant="outlined" onClick={() => handleFacilityAction(facilityBooking, 'cancel')}>
                              cancel
                            </Button>
                          )}
                        </Box>
                      </TableCell>
                    </TableRow>
                  ))}
                  {facilityBookings.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={9}>
                        <Typography color="text.secondary">No facility bookings yet.</Typography>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>

          {canManage && (
            <Paper component="form" onSubmit={handleCreateFacility} sx={{ p: 2, mb: 2 }}>
              <Typography variant="h6" gutterBottom>New Facility (Manager/Admin)</Typography>
              <Grid container spacing={2} alignItems="center">
                <Grid item xs={12} md={2}>
                  <FormControl fullWidth size="small" required>
                    <InputLabel>Hotel</InputLabel>
                    <Select
                      value={facilityAdminForm.hotel} label="Hotel"
                      onChange={(e) => setFacilityAdminForm({ ...facilityAdminForm, hotel: e.target.value })}
                    >
                      {hotels.map((hotel) => (
                        <MenuItem key={hotel.id} value={hotel.id}>{hotel.name}</MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12} md={2}>
                  <TextField
                    required fullWidth size="small" label="Name"
                    value={facilityAdminForm.name}
                    onChange={(e) => setFacilityAdminForm({ ...facilityAdminForm, name: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12} md={2}>
                  <FormControl fullWidth size="small">
                    <InputLabel>Type</InputLabel>
                    <Select
                      value={facilityAdminForm.facility_type} label="Type"
                      onChange={(e) => setFacilityAdminForm({ ...facilityAdminForm, facility_type: e.target.value })}
                    >
                      {FACILITY_TYPES.map((type) => (
                        <MenuItem key={type} value={type}>{type}</MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={6} md={1}>
                  <TextField
                    fullWidth size="small" type="number" label="Capacity"
                    inputProps={{ min: 1 }}
                    value={facilityAdminForm.capacity}
                    onChange={(e) => setFacilityAdminForm({ ...facilityAdminForm, capacity: e.target.value })}
                  />
                </Grid>
                <Grid item xs={6} md={1}>
                  <TextField
                    required fullWidth size="small" type="number" label="Price"
                    inputProps={{ min: 0, step: '0.01' }}
                    value={facilityAdminForm.price}
                    onChange={(e) => setFacilityAdminForm({ ...facilityAdminForm, price: e.target.value })}
                  />
                </Grid>
                <Grid item xs={6} md={1}>
                  <FormControl fullWidth size="small">
                    <InputLabel>Pricing</InputLabel>
                    <Select
                      value={facilityAdminForm.pricing_type} label="Pricing"
                      onChange={(e) => setFacilityAdminForm({ ...facilityAdminForm, pricing_type: e.target.value })}
                    >
                      <MenuItem value="per_person">Per Person</MenuItem>
                      <MenuItem value="per_booking">Per Booking</MenuItem>
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={6} md={1}>
                  <TextField
                    fullWidth size="small" type="number" label="Minutes"
                    inputProps={{ min: 1 }}
                    value={facilityAdminForm.duration_minutes}
                    onChange={(e) => setFacilityAdminForm({ ...facilityAdminForm, duration_minutes: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12} md={2}>
                  <TextField
                    fullWidth size="small" label="Location"
                    value={facilityAdminForm.location}
                    onChange={(e) => setFacilityAdminForm({ ...facilityAdminForm, location: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12} md={8}>
                  <TextField
                    fullWidth size="small" label="Description"
                    value={facilityAdminForm.description}
                    onChange={(e) => setFacilityAdminForm({ ...facilityAdminForm, description: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12} md={4}>
                  <Button type="submit" variant="contained" startIcon={<AddIcon />}>
                    Add Facility
                  </Button>
                </Grid>
              </Grid>
            </Paper>
          )}

          <Paper sx={{ p: 2 }}>
            <Typography variant="h6" gutterBottom>Available Facilities</Typography>
            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Facility</TableCell>
                    <TableCell>Hotel</TableCell>
                    <TableCell>Type</TableCell>
                    <TableCell>Capacity</TableCell>
                    <TableCell>Price</TableCell>
                    <TableCell>Pricing</TableCell>
                    <TableCell>Status</TableCell>
                    {canManage && <TableCell align="right">Actions</TableCell>}
                  </TableRow>
                </TableHead>
                <TableBody>
                  {facilities.map((facility) => (
                    <TableRow key={facility.id} hover>
                      <TableCell>
                        <Typography variant="body2" fontWeight={600}>{facility.name}</Typography>
                        <Typography variant="caption" color="text.secondary">
                          {facility.location || '—'}
                        </Typography>
                      </TableCell>
                      <TableCell>{facility.hotel_name}</TableCell>
                      <TableCell>{facility.facility_type}</TableCell>
                      <TableCell>{facility.capacity}</TableCell>
                      <TableCell>£{facility.price} {facility.currency}</TableCell>
                      <TableCell>{facility.pricing_type} · {facility.duration_minutes}m</TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          label={facility.is_active ? 'active' : 'inactive'}
                          color={facility.is_active ? 'success' : 'default'}
                        />
                      </TableCell>
                      {canManage && (
                        <TableCell align="right">
                          <IconButton size="small" color="error" onClick={() => handleDeleteFacility(facility)}>
                            <DeleteIcon fontSize="small" />
                          </IconButton>
                        </TableCell>
                      )}
                    </TableRow>
                  ))}
                  {facilities.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={canManage ? 8 : 7}>
                        <Typography color="text.secondary">No facilities configured yet.</Typography>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>
        </>
      )}

      {/* ===================== Tab 2: Laundry ===================== */}
      {tab === 2 && (
        <>
          <Paper component="form" onSubmit={handleCreateLaundryOrder} sx={{ p: 2, mb: 2 }}>
            <Typography variant="h6" gutterBottom>New Laundry Order</Typography>
            <Grid container spacing={2}>
              {isStaff && (
                <Grid item xs={12} md={3}>
                  <FormControl fullWidth size="small">
                    <InputLabel>Hotel (if no booking)</InputLabel>
                    <Select
                      value={laundryForm.hotel} label="Hotel (if no booking)"
                      onChange={(e) => setLaundryForm({ ...laundryForm, hotel: e.target.value })}
                    >
                      <MenuItem value="">Use booking hotel</MenuItem>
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
                    value={laundryForm.booking} label="Booking"
                    onChange={(e) => setLaundryForm({ ...laundryForm, booking: e.target.value })}
                  >
                    <MenuItem value="">
                      {isStaff ? 'No linked booking' : 'Select your active booking'}
                    </MenuItem>
                    {(isStaff ? bookings : activeBookings).map((booking) => (
                      <MenuItem key={booking.id} value={booking.id}>
                        {booking.booking_reference || `Booking #${booking.id}`}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              </Grid>
              <Grid item xs={12} md={2}>
                <TextField
                  required fullWidth size="small" type="datetime-local" label="Pickup"
                  InputLabelProps={{ shrink: true }}
                  value={laundryForm.pickup_at}
                  onChange={(e) => setLaundryForm({ ...laundryForm, pickup_at: e.target.value })}
                />
              </Grid>
              <Grid item xs={12} md={2}>
                <TextField
                  required fullWidth size="small" type="datetime-local" label="Delivery"
                  InputLabelProps={{ shrink: true }}
                  value={laundryForm.delivery_at}
                  onChange={(e) => setLaundryForm({ ...laundryForm, delivery_at: e.target.value })}
                />
              </Grid>
              <Grid item xs={12} md={2}>
                <FormControlLabel
                  control={(
                    <Checkbox
                      checked={laundryForm.express}
                      onChange={(e) => setLaundryForm({ ...laundryForm, express: e.target.checked })}
                    />
                  )}
                  label="Express (50% surcharge)"
                />
              </Grid>
              <Grid item xs={12}>
                {laundryForm.items.map((entry, index) => (
                  <Grid container spacing={1} key={index} sx={{ mb: 1 }}>
                    <Grid item xs={8}>
                      <FormControl fullWidth size="small">
                        <InputLabel>Laundry Item</InputLabel>
                        <Select
                          value={entry.item} label="Laundry Item"
                          onChange={(e) => updateLaundryItem(index, 'item', e.target.value)}
                        >
                          {visibleLaundryPrices.map((priceItem) => (
                            <MenuItem key={priceItem.id} value={priceItem.id}>
                              {priceItem.name} — £{priceItem.price}
                            </MenuItem>
                          ))}
                        </Select>
                      </FormControl>
                    </Grid>
                    <Grid item xs={3}>
                      <TextField
                        fullWidth size="small" type="number" label="Qty"
                        inputProps={{ min: 1, max: 100 }}
                        value={entry.quantity}
                        onChange={(e) => updateLaundryItem(index, 'quantity', e.target.value)}
                      />
                    </Grid>
                    <Grid item xs={1}>
                      <IconButton onClick={() => removeLaundryItem(index)}>
                        <DeleteIcon />
                      </IconButton>
                    </Grid>
                  </Grid>
                ))}
                <Button size="small" startIcon={<AddIcon />} onClick={addLaundryItem}>
                  Add Item
                </Button>
              </Grid>
              <Grid item xs={12} md={9}>
                <TextField
                  fullWidth size="small" label="Notes"
                  value={laundryForm.notes}
                  onChange={(e) => setLaundryForm({ ...laundryForm, notes: e.target.value })}
                />
              </Grid>
              <Grid item xs={12} md={3}>
                <Button type="submit" variant="contained">Place Laundry Order</Button>
              </Grid>
            </Grid>
          </Paper>

          <Paper sx={{ p: 2, mb: 2 }}>
            <Typography variant="h6" gutterBottom>Laundry Orders</Typography>
            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Reference</TableCell>
                    <TableCell>Guest / Booking</TableCell>
                    <TableCell>Pickup → Delivery</TableCell>
                    <TableCell>Items</TableCell>
                    <TableCell>Total</TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell>Payment</TableCell>
                    <TableCell align="right">Actions</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {laundryOrders.map((order) => (
                    <TableRow key={order.id} hover>
                      <TableCell>
                        {order.request_reference}
                        {order.express && (
                          <Chip size="small" label="express" color="warning" sx={{ ml: 0.5 }} />
                        )}
                      </TableCell>
                      <TableCell>
                        {order.guest_name || '—'}
                        <Typography variant="caption" display="block" color="text.secondary">
                          {order.booking_reference || '—'}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        {formatDateTime(order.pickup_at)}
                        <Typography variant="caption" display="block" color="text.secondary">
                          → {formatDateTime(order.delivery_at)}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        {(order.items || []).map((item) => (
                          <Typography key={item.id} variant="caption" display="block">
                            {item.quantity} × {item.item_name} (£{item.unit_price})
                          </Typography>
                        ))}
                      </TableCell>
                      <TableCell>£{order.total_price}</TableCell>
                      <TableCell><Chip size="small" label={order.status} /></TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          label={order.payment_status}
                          color={order.payment_status === 'paid' ? 'success' : 'default'}
                        />
                      </TableCell>
                      <TableCell align="right">
                        <Box sx={{ display: 'flex', gap: 0.5, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                          {isStaff && (LAUNDRY_NEXT[order.status] || []).map((next) => (
                            <Button
                              key={next} size="small" variant="outlined"
                              onClick={() => handleLaundryStatus(order, next)}
                            >
                              {next}
                            </Button>
                          ))}
                          {isStaff && order.payment_status === 'unpaid'
                            && order.booking && Number(order.total_price) > 0
                            && !['cancelled', 'delivered'].includes(order.status) && (
                            <Button
                              size="small" variant="contained"
                              onClick={() => handleLaundryAction(order, 'charge_to_booking')}
                            >
                              charge
                            </Button>
                          )}
                          {['requested', 'picked_up', 'processing', 'ready'].includes(order.status)
                            && (isStaff || order.payment_status === 'unpaid') && (
                            <Button
                              size="small" variant="outlined" color="error"
                              onClick={() => handleLaundryAction(order, 'cancel')}
                            >
                              cancel
                            </Button>
                          )}
                        </Box>
                      </TableCell>
                    </TableRow>
                  ))}
                  {laundryOrders.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={8}>
                        <Typography color="text.secondary">No laundry orders yet.</Typography>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>

          {canManage && (
            <Paper component="form" onSubmit={handleCreateLaundryPrice} sx={{ p: 2, mb: 2 }}>
              <Typography variant="h6" gutterBottom>New Laundry Price (Manager/Admin)</Typography>
              <Grid container spacing={2} alignItems="center">
                <Grid item xs={12} md={2}>
                  <FormControl fullWidth size="small" required>
                    <InputLabel>Hotel</InputLabel>
                    <Select
                      value={laundryPriceForm.hotel} label="Hotel"
                      onChange={(e) => setLaundryPriceForm({ ...laundryPriceForm, hotel: e.target.value })}
                    >
                      {hotels.map((hotel) => (
                        <MenuItem key={hotel.id} value={hotel.id}>{hotel.name}</MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12} md={3}>
                  <TextField
                    required fullWidth size="small" label="Item Name"
                    value={laundryPriceForm.name}
                    onChange={(e) => setLaundryPriceForm({ ...laundryPriceForm, name: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12} md={2}>
                  <TextField
                    fullWidth size="small" label="Type"
                    value={laundryPriceForm.item_type}
                    onChange={(e) => setLaundryPriceForm({ ...laundryPriceForm, item_type: e.target.value })}
                  />
                </Grid>
                <Grid item xs={6} md={2}>
                  <TextField
                    required fullWidth size="small" type="number" label="Price"
                    inputProps={{ min: 0, step: '0.01' }}
                    value={laundryPriceForm.price}
                    onChange={(e) => setLaundryPriceForm({ ...laundryPriceForm, price: e.target.value })}
                  />
                </Grid>
                <Grid item xs={6} md={3}>
                  <Button type="submit" variant="contained" startIcon={<AddIcon />}>
                    Add Price
                  </Button>
                </Grid>
              </Grid>
            </Paper>
          )}

          <Paper sx={{ p: 2 }}>
            <Typography variant="h6" gutterBottom>Laundry Price List</Typography>
            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Item</TableCell>
                    <TableCell>Hotel</TableCell>
                    <TableCell>Type</TableCell>
                    <TableCell>Price</TableCell>
                    <TableCell>Status</TableCell>
                    {canManage && <TableCell align="right">Actions</TableCell>}
                  </TableRow>
                </TableHead>
                <TableBody>
                  {laundryPrices.map((priceItem) => (
                    <TableRow key={priceItem.id} hover>
                      <TableCell>{priceItem.name}</TableCell>
                      <TableCell>{priceItem.hotel_name}</TableCell>
                      <TableCell>{priceItem.item_type || '—'}</TableCell>
                      <TableCell>£{priceItem.price} {priceItem.currency}</TableCell>
                      <TableCell>
                        <Chip
                          size="small"
                          label={priceItem.is_active ? 'active' : 'inactive'}
                          color={priceItem.is_active ? 'success' : 'default'}
                        />
                      </TableCell>
                      {canManage && (
                        <TableCell align="right">
                          <IconButton size="small" color="error" onClick={() => handleDeleteLaundryPrice(priceItem)}>
                            <DeleteIcon fontSize="small" />
                          </IconButton>
                        </TableCell>
                      )}
                    </TableRow>
                  ))}
                  {laundryPrices.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={canManage ? 6 : 5}>
                        <Typography color="text.secondary">No laundry prices configured yet.</Typography>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>
        </>
      )}
      </Container>
    </>
  );
};

export default GuestServicesPage;
