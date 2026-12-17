import { useEffect, useMemo, useState } from 'react';
import {
  Alert, Autocomplete, Box, Button, Card, CardContent, CircularProgress, Container,
  FormControl, FormControlLabel, Grid, InputLabel, MenuItem, Radio,
  RadioGroup, Select, Stack, TextField, Typography,
} from '@mui/material';
import { PhoneInTalk, Save, Search } from '@mui/icons-material';
import { bookingService, hotelService } from '../../services';

const roomTypes = [
  { value: 'standard', label: 'Standard' },
  { value: 'deluxe', label: 'Deluxe' },
  { value: 'suite', label: 'Suite' },
  { value: 'penthouse', label: 'Penthouse' },
];

const formatLocalDate = date => [
  date.getFullYear(),
  String(date.getMonth() + 1).padStart(2, '0'),
  String(date.getDate()).padStart(2, '0'),
].join('-');
const today = () => formatLocalDate(new Date());
const tomorrow = () => {
  const date = new Date();
  date.setDate(date.getDate() + 1);
  return formatLocalDate(date);
};

const StaffPhoneBooking = () => {
  const [hotels, setHotels] = useState([]);
  const [loadingHotels, setLoadingHotels] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [guestMode, setGuestMode] = useState('new');
  const [guestSearch, setGuestSearch] = useState('');
  const [guestResults, setGuestResults] = useState([]);
  const [searchingGuests, setSearchingGuests] = useState(false);
  const [selectedGuest, setSelectedGuest] = useState(null);
  const [form, setForm] = useState({
    hotel_id: '',
    room_type_category: 'standard',
    check_in_date: tomorrow(),
    check_out_date: '',
    guests_count: 1,
    full_name: '',
    email: '',
    phone: '',
    guest_user_id: '',
  });
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    const loadHotels = async () => {
      const response = await hotelService.getAll({ is_active: true, page_size: 200 });
      if (!active) return;
      if (response.success) {
        const rows = response.data?.results || response.data || [];
        setHotels(Array.isArray(rows) ? rows : []);
        if (rows.length === 1) setForm(current => ({ ...current, hotel_id: String(rows[0].id) }));
      } else {
        setError('Unable to load hotels available to your account.');
      }
      setLoadingHotels(false);
    };
    loadHotels();
    return () => { active = false; };
  }, []);

  const selectedHotel = useMemo(
    () => hotels.find(hotel => String(hotel.id) === String(form.hotel_id)),
    [hotels, form.hotel_id],
  );

  const searchExistingGuests = async () => {
    const query = guestSearch.trim();
    if (!form.hotel_id) {
      setError('Select a hotel before searching its guest records.');
      return;
    }
    if (query.length < 3) {
      setError('Enter at least 3 characters to search guest records.');
      return;
    }
    setSearchingGuests(true);
    setError('');
    const response = await bookingService.searchGuests(query, form.hotel_id);
    setSearchingGuests(false);
    if (response.success) {
      setGuestResults(Array.isArray(response.data) ? response.data : []);
      if (!response.data?.length) setError('No previous guest records matched this search in your accessible hotels.');
    } else {
      setGuestResults([]);
      setError(typeof response.error?.q === 'string' ? response.error.q : 'Unable to search guest records.');
    }
  };

  const update = (field, value) => {
    setForm(current => ({ ...current, [field]: value }));
    setResult(null);
    setError('');
  };

  const submit = async event => {
    event.preventDefault();
    setError('');
    setResult(null);

    if (!form.hotel_id || !form.full_name.trim()) {
      setError('Select a hotel and enter the primary guest name.');
      return;
    }
    if (!form.check_in_date || !form.check_out_date || form.check_out_date <= form.check_in_date) {
      setError('Check-out date must be later than check-in date.');
      return;
    }
    if (guestMode === 'existing' && !/^\d+$/.test(form.guest_user_id)) {
      setError('Enter the numeric ID of an existing guest account.');
      return;
    }

    const payload = {
      rooms: [{
        hotel_id: Number(form.hotel_id),
        room_type_category: form.room_type_category,
        check_in_date: form.check_in_date,
        check_out_date: form.check_out_date,
        guests_count: Number(form.guests_count),
      }],
      primary_guest: {
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
      },
      ...(guestMode === 'new'
        ? { create_guest_account: true }
        : { guest_user_id: Number(form.guest_user_id) }),
    };

    setSubmitting(true);
    const response = await bookingService.createPhoneBooking(payload);
    setSubmitting(false);
    if (response.success) {
      setResult(response.data);
      setForm(current => ({
        ...current,
        full_name: '',
        email: '',
        phone: '',
        guest_user_id: '',
      }));
    } else {
      const detail = response.error?.detail || response.error?.rooms
        || response.error?.guest_user_id || response.error?.primary_guest
        || response.error?.non_field_errors;
      setError(typeof detail === 'string' ? detail : 'The booking could not be created. Check the details and room availability.');
    }
  };

  return (
    <Container maxWidth="md" sx={{ py: 4 }}>
      <Stack spacing={3}>
        <Box>
          <Stack direction="row" spacing={1.5} alignItems="center">
            <PhoneInTalk color="primary" fontSize="large" />
            <Typography variant="h4" fontWeight={700}>Phone Reservation</Typography>
          </Stack>
          <Typography color="text.secondary" sx={{ mt: 1 }}>
            Create a reservation on behalf of a caller. Payment remains pending until a supported payment method is completed.
          </Typography>
        </Box>

        {error && <Alert severity="error">{error}</Alert>}
        {result && (
          <Alert severity="success">
            Reservation created. Order: {result.order_reference || result.id}. Payment status: pending.
            {Array.isArray(result.bookings) && result.bookings.map(item => (
              <Box key={item.id}>Booking reference: {item.booking_reference}</Box>
            ))}
          </Alert>
        )}

        <Card variant="outlined">
          <CardContent component="form" onSubmit={submit}>
            <Stack spacing={3}>
              <Typography variant="h6">Guest information</Typography>
              <FormControl>
                <RadioGroup row value={guestMode} onChange={event => setGuestMode(event.target.value)}>
                  <FormControlLabel value="new" control={<Radio />} label="New phone guest" />
                  <FormControlLabel value="existing" control={<Radio />} label="Existing guest account" />
                </RadioGroup>
              </FormControl>
              {guestMode === 'existing' && (
                <Stack spacing={1.5}>
                  <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
                    <TextField
                      fullWidth
                      label="Search previous guests"
                      value={guestSearch}
                      onChange={event => setGuestSearch(event.target.value)}
                      onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); searchExistingGuests(); } }}
                      helperText="Search by name, email, phone or username. Results are limited to guests with bookings in your accessible hotels."
                    />
                    <Button
                      variant="outlined"
                      startIcon={searchingGuests ? <CircularProgress size={16} /> : <Search />}
                      onClick={searchExistingGuests}
                      disabled={searchingGuests || guestSearch.trim().length < 3}
                    >
                      Search
                    </Button>
                  </Stack>
                  {guestResults.length > 0 && (
                    <Autocomplete
                      options={guestResults}
                      value={selectedGuest}
                      getOptionLabel={option => `${option.full_name} · ${option.email || option.phone || `ID ${option.id}`}`}
                      isOptionEqualToValue={(option, value) => option.id === value.id}
                      onChange={(_, guest) => {
                        setSelectedGuest(guest);
                        update('guest_user_id', guest ? String(guest.id) : '');
                        if (guest) {
                          setForm(current => ({
                            ...current,
                            guest_user_id: String(guest.id),
                            full_name: guest.full_name || '',
                            email: guest.email || '',
                            phone: guest.phone || '',
                          }));
                        }
                      }}
                      renderInput={params => <TextField {...params} label="Select existing guest" required />}
                    />
                  )}
                </Stack>
              )}
              <TextField label="Primary guest full name" value={form.full_name} onChange={event => update('full_name', event.target.value)} required inputProps={{ maxLength: 200 }} />
              <Grid container spacing={2}>
                <Grid item xs={12} sm={6}>
                  <TextField fullWidth label="Email (optional)" type="email" value={form.email} onChange={event => update('email', event.target.value)} inputProps={{ maxLength: 254 }} />
                </Grid>
                <Grid item xs={12} sm={6}>
                  <TextField fullWidth label="Phone (optional)" value={form.phone} onChange={event => update('phone', event.target.value)} inputProps={{ maxLength: 20 }} />
                </Grid>
              </Grid>

              <Typography variant="h6">Reservation details</Typography>
              {loadingHotels ? <CircularProgress size={24} /> : (
                <FormControl fullWidth required>
                  <InputLabel>Hotel</InputLabel>
                  <Select
                    label="Hotel"
                    value={form.hotel_id}
                    onChange={event => {
                      update('hotel_id', event.target.value);
                      setGuestSearch('');
                      setGuestResults([]);
                      setSelectedGuest(null);
                      setForm(current => ({
                        ...current,
                        hotel_id: event.target.value,
                        guest_user_id: '',
                        full_name: '',
                        email: '',
                        phone: '',
                      }));
                    }}
                  >
                    {hotels.map(hotel => <MenuItem key={hotel.id} value={String(hotel.id)}>{hotel.name}</MenuItem>)}
                  </Select>
                </FormControl>
              )}
              {!loadingHotels && hotels.length === 0 && <Alert severity="warning">No active hotels are available to your staff account.</Alert>}
              <Grid container spacing={2}>
                <Grid item xs={12} sm={6}>
                  <FormControl fullWidth>
                    <InputLabel>Room type</InputLabel>
                    <Select label="Room type" value={form.room_type_category} onChange={event => update('room_type_category', event.target.value)}>
                      {roomTypes.map(type => <MenuItem key={type.value} value={type.value}>{type.label}</MenuItem>)}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12} sm={6}>
                  <TextField fullWidth label="Number of guests" type="number" value={form.guests_count} onChange={event => update('guests_count', event.target.value)} inputProps={{ min: 1, max: 20 }} />
                </Grid>
                <Grid item xs={12} sm={6}>
                  <TextField fullWidth label="Check-in" type="date" value={form.check_in_date} onChange={event => update('check_in_date', event.target.value)} InputLabelProps={{ shrink: true }} inputProps={{ min: today() }} required />
                </Grid>
                <Grid item xs={12} sm={6}>
                  <TextField fullWidth label="Check-out" type="date" value={form.check_out_date} onChange={event => update('check_out_date', event.target.value)} InputLabelProps={{ shrink: true }} inputProps={{ min: form.check_in_date || today() }} required />
                </Grid>
              </Grid>
              {selectedHotel && <Typography variant="caption" color="text.secondary">Availability and final pricing are verified by the server when the reservation is submitted.</Typography>}
              {guestMode === 'new' && <Alert severity="info">A new internal guest profile will be created without login credentials. Account verification and password setup must happen separately.</Alert>}
              <Box display="flex" justifyContent="flex-end">
                <Button type="submit" variant="contained" startIcon={submitting ? <CircularProgress size={18} color="inherit" /> : <Save />} disabled={submitting || loadingHotels || hotels.length === 0}>
                  {submitting ? 'Creating reservation…' : 'Create phone reservation'}
                </Button>
              </Box>
            </Stack>
          </CardContent>
        </Card>
      </Stack>
    </Container>
  );
};

export default StaffPhoneBooking;
