/**
 * Restaurant POS & Room Service page.
 * Loads real restaurants, menus, tables and orders from the REST API.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Box, Button, Chip, Container, FormControl, Grid, InputLabel,
  MenuItem, Paper, Select, Tab, Tabs, TextField, Typography, IconButton,
} from '@mui/material';
import { Delete as DeleteIcon, Add as AddIcon, Refresh as RefreshIcon } from '@mui/icons-material';
import restaurantService from '../../services/restaurantService';
import hotelService from '../../services/hotelService';
import { bookingService } from '../../services';
import { useAuth } from '../../context/AuthContext';
import Hero from '../../components/landing/Hero';
import { useNotification } from '../../hooks/useNotification';

const ORDER_STATUSES = [
  'pending', 'accepted', 'preparing', 'ready', 'served', 'delivered',
  'completed', 'cancelled',
];

const RestaurantPOSPage = () => {
  const { user } = useAuth();
  const { showSuccess, showError } = useNotification();
  const isStaffRole = ['staff', 'manager', 'admin'].includes(user?.role);
  const canManageConfig = ['manager', 'admin'].includes(user?.role);

  const [tab, setTab] = useState(0);
  const [loading, setLoading] = useState(false);
  const [restaurants, setRestaurants] = useState([]);
  const [hotels, setHotels] = useState([]);
  const [selectedRestaurant, setSelectedRestaurant] = useState('');
  const [menuItems, setMenuItems] = useState([]);
  const [orders, setOrders] = useState([]);
  const [bookings, setBookings] = useState([]);

  const [restaurantForm, setRestaurantForm] = useState({
    hotel: '', name: '', description: '', location: '', capacity: 0, phone: '',
  });
  const [menuForm, setMenuForm] = useState({
    restaurant: '', name: '', description: '', price: '', stock_quantity: '',
  });
  const [orderForm, setOrderForm] = useState({
    order_type: 'dine_in', booking: '', table: '', notes: '',
    items: [{ menu_item: '', quantity: 1 }],
  });

  const selectedRestaurantObj = useMemo(
    () => restaurants.find((r) => String(r.id) === String(selectedRestaurant)),
    [restaurants, selectedRestaurant]
  );

  const loadRestaurants = useCallback(async () => {
    const result = await restaurantService.getRestaurants();
    if (result.success) {
      const list = result.data || [];
      setRestaurants(list);
      setSelectedRestaurant((prev) => {
        if (prev && list.some((r) => String(r.id) === String(prev))) return prev;
        return list.length > 0 ? String(list[0].id) : '';
      });
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Failed to load restaurants');
    }
  }, [showError]);

  const loadRestaurantData = useCallback(async () => {
    if (!selectedRestaurant) return;
    const [menuResult, ordersResult] = await Promise.all([
      restaurantService.getMenuItems({ restaurant: selectedRestaurant }),
      restaurantService.getOrders({ restaurant: selectedRestaurant }),
    ]);
    if (menuResult.success) setMenuItems(menuResult.data || []);
    if (ordersResult.success) setOrders(ordersResult.data || []);
  }, [selectedRestaurant]);

  useEffect(() => {
    loadRestaurants();
    if (isStaffRole) {
      hotelService.getAll().then((result) => {
        if (result.success) setHotels(result.data.results || result.data || []);
      });
    } else {
      bookingService.getAll().then((result) => {
        if (result.success) setBookings(result.data.results || result.data || []);
      });
    }
  }, [isStaffRole, loadRestaurants]);

  useEffect(() => {
    loadRestaurantData();
  }, [loadRestaurantData]);

  useEffect(() => {
    if (restaurants.length === 0) return;
    if (!selectedRestaurant || !restaurants.some((r) => String(r.id) === selectedRestaurant)) {
      setSelectedRestaurant(String(restaurants[0].id));
    }
    if (!orderForm.order_type || !isStaffRole) {
      setOrderForm((prev) => ({ ...prev, order_type: isStaffRole ? prev.order_type : 'room_service' }));
    }
  }, [restaurants, selectedRestaurant, isStaffRole, orderForm.order_type]);

  const refresh = async () => {
    setLoading(true);
    await loadRestaurants();
    await loadRestaurantData();
    setLoading(false);
  };

  const handleCreateRestaurant = async (event) => {
    event.preventDefault();
    const payload = {
      ...restaurantForm,
      hotel: Number(restaurantForm.hotel),
      capacity: Number(restaurantForm.capacity || 0),
    };
    const result = await restaurantService.createRestaurant(payload);
    if (result.success) {
      showSuccess('Restaurant created');
      setRestaurantForm({ hotel: '', name: '', description: '', location: '', capacity: 0, phone: '' });
      loadRestaurants();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Could not create restaurant');
    }
  };

  const handleCreateMenuItem = async (event) => {
    event.preventDefault();
    const targetRestaurant = menuForm.restaurant || selectedRestaurant;
    if (!targetRestaurant) {
      showError('Select a restaurant first');
      return;
    }
    const payload = {
      restaurant: Number(targetRestaurant),
      name: menuForm.name,
      description: menuForm.description,
      price: menuForm.price,
      is_available: true,
      is_active: true,
    };
    if (menuForm.stock_quantity !== '') {
      payload.stock_quantity = Number(menuForm.stock_quantity);
    }
    const result = await restaurantService.createMenuItem(payload);
    if (result.success) {
      showSuccess('Menu item added');
      setMenuForm({ restaurant: '', name: '', description: '', price: '', stock_quantity: '' });
      loadRestaurantData();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Could not add menu item');
    }
  };

  const handleDeleteMenuItem = async (id) => {
    const result = await restaurantService.deleteMenuItem(id);
    if (result.success) {
      showSuccess('Menu item removed');
      loadRestaurantData();
    } else {
      showError('Could not remove menu item');
    }
  };

  const updateOrderItem = (index, field, value) => {
    setOrderForm((prev) => ({
      ...prev,
      items: prev.items.map((item, i) => (i === index ? { ...item, [field]: value } : item)),
    }));
  };

  const addOrderItem = () => {
    setOrderForm((prev) => ({
      ...prev,
      items: [...prev.items, { menu_item: '', quantity: 1 }],
    }));
  };

  const removeOrderItem = (index) => {
    setOrderForm((prev) => ({
      ...prev,
      items: prev.items.length > 1 ? prev.items.filter((_, i) => i !== index) : prev.items,
    }));
  };

  const handleCreateOrder = async (event) => {
    event.preventDefault();
    if (!selectedRestaurant) {
      showError('Select a restaurant');
      return;
    }
    const items = orderForm.items
      .filter((item) => item.menu_item)
      .map((item) => ({ menu_item: Number(item.menu_item), quantity: Number(item.quantity || 1) }));
    if (items.length === 0) {
      showError('Add at least one menu item');
      return;
    }
    const payload = {
      restaurant: Number(selectedRestaurant),
      order_type: orderForm.order_type,
      items,
      notes: orderForm.notes,
    };
    if (orderForm.booking) payload.booking = Number(orderForm.booking);
    if (orderForm.table) payload.table = Number(orderForm.table);
    const result = await restaurantService.createOrder(payload);
    if (result.success) {
      showSuccess(`Order ${result.data.order_reference} created`);
      setOrderForm({
        order_type: isStaffRole ? 'dine_in' : 'room_service',
        booking: '', table: '', notes: '', items: [{ menu_item: '', quantity: 1 }],
      });
      loadRestaurantData();
    } else {
      showError(typeof result.error === 'string' ? result.error : JSON.stringify(result.error));
    }
  };

  const handleStatus = async (order, status) => {
    const result = await restaurantService.updateOrderStatus(order.id, status);
    if (result.success) {
      showSuccess(`Order ${order.order_reference} -> ${status}`);
      loadRestaurantData();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Status update failed');
    }
  };

  const handleCharge = async (order) => {
    const bookingId = order.booking || window.prompt('Booking ID to charge this order to:');
    if (!bookingId) return;
    const result = await restaurantService.chargeOrderToBooking(order.id, Number(bookingId));
    if (result.success) {
      showSuccess('Charged to booking');
      loadRestaurantData();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Charge failed');
    }
  };

  const handleMarkPaid = async (order) => {
    const result = await restaurantService.markOrderPaid(order.id, order.total_amount);
    if (result.success) {
      showSuccess('Order marked paid');
      loadRestaurantData();
    } else {
      showError(typeof result.error === 'string' ? result.error : 'Payment failed');
    }
  };

  return (
    <>
      {!isStaffRole && <Hero initialCollapsed hideBottomNav />}
      <Container maxWidth="xl" sx={{ py: 3 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
        <Box>
          <Typography variant="h5" fontWeight={700}>Restaurants & Room Service</Typography>
          <Typography variant="body2" color="text.secondary">
            Manage restaurants, menus and guest orders with room-charge billing.
          </Typography>
        </Box>
        <Button onClick={refresh} startIcon={<RefreshIcon />} disabled={loading}>
          Refresh
        </Button>
      </Box>

      <Paper sx={{ p: 2, mb: 2 }}>
        <Tabs value={tab} onChange={(_, value) => setTab(value)}>
          <Tab label="Orders & POS" />
          <Tab label="Menu" />
          {canManageConfig && <Tab label="Restaurants" />}
        </Tabs>
      </Paper>

      <Paper sx={{ p: 2, mb: 2 }}>
        <Grid container spacing={2} alignItems="center">
          <Grid item xs={12} md={4}>
            <FormControl fullWidth size="small">
              <InputLabel>Restaurant</InputLabel>
              <Select
                value={selectedRestaurant}
                label="Restaurant"
                onChange={(e) => setSelectedRestaurant(String(e.target.value))}
              >
                {restaurants.length === 0 && (
                  <MenuItem value="" disabled>No restaurants available</MenuItem>
                )}
                {restaurants.map((restaurant) => (
                  <MenuItem key={restaurant.id} value={String(restaurant.id)}>
                    {restaurant.name} — {restaurant.hotel_name}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          </Grid>
          <Grid item xs={12} md={8}>
            {selectedRestaurantObj && (
              <Typography variant="body2" color="text.secondary">
                {selectedRestaurantObj.description || 'No description'} · Location:{' '}
                {selectedRestaurantObj.location || 'N/A'} · Capacity:{' '}
                {selectedRestaurantObj.capacity}
              </Typography>
            )}
          </Grid>
        </Grid>
      </Paper>

      {tab === 0 && (
        <Grid container spacing={2}>
          <Grid item xs={12} lg={5}>
            <Paper component="form" onSubmit={handleCreateOrder} sx={{ p: 2 }}>
              <Typography variant="h6" gutterBottom>New Order</Typography>
              <Grid container spacing={2}>
                <Grid item xs={12} sm={6}>
                  <FormControl fullWidth size="small">
                    <InputLabel>Order Type</InputLabel>
                    <Select
                      value={orderForm.order_type}
                      label="Order Type"
                      onChange={(e) => setOrderForm({ ...orderForm, order_type: e.target.value })}
                    >
                      {isStaffRole && <MenuItem value="dine_in">Dine In</MenuItem>}
                      {isStaffRole && <MenuItem value="pos">POS / Walk-in</MenuItem>}
                      {isStaffRole && <MenuItem value="takeaway">Takeaway</MenuItem>}
                      <MenuItem value="room_service">Room Service</MenuItem>
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12} sm={6}>
                  {isStaffRole ? (
                    <TextField
                      fullWidth size="small" label="Booking ID (room service)"
                      value={orderForm.booking}
                      onChange={(e) => setOrderForm({ ...orderForm, booking: e.target.value })}
                    />
                  ) : (
                    <FormControl fullWidth size="small" required>
                      <InputLabel>Booking</InputLabel>
                      <Select
                        value={orderForm.booking}
                        label="Booking"
                        onChange={(e) => setOrderForm({ ...orderForm, booking: e.target.value })}
                      >
                        <MenuItem value="" disabled>Select your active booking</MenuItem>
                        {bookings
                          .filter((b) => ['confirmed', 'checked_in'].includes(b.status))
                          .map((booking) => (
                            <MenuItem key={booking.id} value={booking.id}>
                              {booking.booking_reference || `Booking #${booking.id}`}
                            </MenuItem>
                          ))}
                      </Select>
                    </FormControl>
                  )}
                </Grid>
                {isStaffRole && (
                  <Grid item xs={12}>
                    <TextField
                      fullWidth size="small" label="Table ID (optional)"
                      value={orderForm.table}
                      onChange={(e) => setOrderForm({ ...orderForm, table: e.target.value })}
                    />
                  </Grid>
                )}
                <Grid item xs={12}>
                  {orderForm.items.map((item, index) => (
                    <Grid container spacing={1} key={index} sx={{ mb: 1 }}>
                      <Grid item xs={8}>
                        <FormControl fullWidth size="small">
                          <InputLabel>Menu Item</InputLabel>
                          <Select
                            value={item.menu_item}
                            label="Menu Item"
                            onChange={(e) => updateOrderItem(index, 'menu_item', e.target.value)}
                          >
                            {menuItems.map((mi) => (
                              <MenuItem key={mi.id} value={mi.id} disabled={!mi.is_available || mi.is_active === false}>
                                {mi.name} — £{mi.price}
                              </MenuItem>
                            ))}
                          </Select>
                        </FormControl>
                      </Grid>
                      <Grid item xs={3}>
                        <TextField
                          fullWidth size="small" type="number" label="Qty"
                          inputProps={{ min: 1, max: 100 }}
                          value={item.quantity}
                          onChange={(e) => updateOrderItem(index, 'quantity', e.target.value)}
                        />
                      </Grid>
                      <Grid item xs={1}>
                        <IconButton onClick={() => removeOrderItem(index)}><DeleteIcon /></IconButton>
                      </Grid>
                    </Grid>
                  ))}
                  <Button size="small" startIcon={<AddIcon />} onClick={addOrderItem}>
                    Add Item
                  </Button>
                </Grid>
                <Grid item xs={12}>
                  <TextField
                    fullWidth size="small" multiline rows={2} label="Notes"
                    value={orderForm.notes}
                    onChange={(e) => setOrderForm({ ...orderForm, notes: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12}>
                  <Button type="submit" variant="contained">Place Order</Button>
                </Grid>
              </Grid>
            </Paper>
          </Grid>

          <Grid item xs={12} lg={7}>
            <Paper sx={{ p: 2 }}>
              <Typography variant="h6" gutterBottom>Orders</Typography>
              {orders.length === 0 ? (
                <Typography color="text.secondary">No orders found.</Typography>
              ) : orders.map((order) => (
                <Box key={order.id} sx={{ py: 1.5, borderBottom: '1px solid #eee' }}>
                  <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center' }}>
                    <Typography fontWeight={600}>{order.order_reference}</Typography>
                    <Chip size="small" label={order.order_type} />
                    <Chip size="small" label={order.status} color="info" />
                    <Chip size="small" label={order.payment_status} color={order.payment_status === 'paid' ? 'success' : 'default'} />
                    <Typography variant="body2">£{order.total_amount}</Typography>
                    <Typography variant="caption" color="text.secondary">
                      Booking: {order.booking_reference || '—'} · Room: {order.room_number || '—'}
                    </Typography>
                  </Box>
                  {order.items?.length > 0 && (
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
                      {order.items.map((item) => `${item.quantity}× ${item.item_name}`).join(', ')}
                    </Typography>
                  )}
                  {isStaffRole && (
                    <Box sx={{ mt: 1, display: 'flex', flexWrap: 'wrap', gap: 1 }}>
                      {order.status !== 'cancelled' && order.status !== 'completed' && (
                        <FormControl size="small" sx={{ minWidth: 140 }}>
                          <InputLabel>Set Status</InputLabel>
                          <Select
                            value="" label="Set Status"
                            onChange={(e) => handleStatus(order, e.target.value)}
                          >
                            {ORDER_STATUSES.filter((s) => s !== order.status).map((status) => (
                              <MenuItem key={status} value={status}>{status}</MenuItem>
                            ))}
                          </Select>
                        </FormControl>
                      )}
                      {order.payment_status === 'unpaid' && (
                        <>
                          <Button size="small" variant="outlined" onClick={() => handleCharge(order)}>
                            Charge to Booking
                          </Button>
                          <Button size="small" variant="contained" onClick={() => handleMarkPaid(order)}>
                            Mark Paid
                          </Button>
                        </>
                      )}
                    </Box>
                  )}
                </Box>
              ))}
            </Paper>
          </Grid>
        </Grid>
      )}

      {tab === 1 && (
        <Grid container spacing={2}>
          {isStaffRole && (
            <Grid item xs={12} md={5}>
              <Paper component="form" onSubmit={handleCreateMenuItem} sx={{ p: 2 }}>
                <Typography variant="h6" gutterBottom>Add Menu Item</Typography>
                <Grid container spacing={2}>
                  <Grid item xs={12}>
                    <TextField
                      required fullWidth size="small" label="Name"
                      value={menuForm.name}
                      onChange={(e) => setMenuForm({ ...menuForm, name: e.target.value })}
                    />
                  </Grid>
                  <Grid item xs={12} sm={6}>
                    <TextField
                      required fullWidth size="small" type="number" label="Price"
                      inputProps={{ min: 0, step: '0.01' }}
                      value={menuForm.price}
                      onChange={(e) => setMenuForm({ ...menuForm, price: e.target.value })}
                    />
                  </Grid>
                  <Grid item xs={12} sm={6}>
                    <TextField
                      fullWidth size="small" type="number" label="Stock Quantity"
                      value={menuForm.stock_quantity}
                      onChange={(e) => setMenuForm({ ...menuForm, stock_quantity: e.target.value })}
                    />
                  </Grid>
                  <Grid item xs={12}>
                    <TextField
                      fullWidth size="small" label="Description"
                      value={menuForm.description}
                      onChange={(e) => setMenuForm({ ...menuForm, description: e.target.value })}
                    />
                  </Grid>
                  <Grid item xs={12}>
                    <Button type="submit" variant="contained">Add Item</Button>
                  </Grid>
                </Grid>
              </Paper>
            </Grid>
          )}
          <Grid item xs={12} md={isStaffRole ? 7 : 12}>
            <Paper sx={{ p: 2 }}>
              <Typography variant="h6" gutterBottom>Menu</Typography>
              {menuItems.length === 0 ? (
                <Typography color="text.secondary">No menu items for this restaurant.</Typography>
              ) : menuItems.map((item) => (
                <Box key={item.id} sx={{ display: 'flex', justifyContent: 'space-between', py: 1, borderBottom: '1px solid #eee' }}>
                  <Box>
                    <Typography fontWeight={600}>{item.name} — £{item.price}</Typography>
                    <Typography variant="caption" color="text.secondary">
                      {item.description || 'No description'} · {item.category_name || 'Uncategorised'} ·
                      {' '}Stock: {item.stock_quantity ?? 'n/a'} · {item.is_available ? 'Available' : 'Unavailable'}
                    </Typography>
                  </Box>
                  {canManageConfig && (
                    <IconButton onClick={() => handleDeleteMenuItem(item.id)}><DeleteIcon /></IconButton>
                  )}
                </Box>
              ))}
            </Paper>
          </Grid>
        </Grid>
      )}

      {tab === 2 && canManageConfig && (
        <Grid container spacing={2}>
          <Grid item xs={12} md={5}>
            <Paper component="form" onSubmit={handleCreateRestaurant} sx={{ p: 2 }}>
              <Typography variant="h6" gutterBottom>New Restaurant</Typography>
              <Grid container spacing={2}>
                <Grid item xs={12}>
                  <FormControl fullWidth size="small" required>
                    <InputLabel>Hotel</InputLabel>
                    <Select
                      value={restaurantForm.hotel} label="Hotel"
                      onChange={(e) => setRestaurantForm({ ...restaurantForm, hotel: e.target.value })}
                    >
                      {hotels.map((hotel) => (
                        <MenuItem key={hotel.id} value={hotel.id}>{hotel.name}</MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Grid>
                <Grid item xs={12}>
                  <TextField
                    required fullWidth size="small" label="Name"
                    value={restaurantForm.name}
                    onChange={(e) => setRestaurantForm({ ...restaurantForm, name: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12} sm={6}>
                  <TextField
                    fullWidth size="small" type="number" label="Capacity"
                    value={restaurantForm.capacity}
                    onChange={(e) => setRestaurantForm({ ...restaurantForm, capacity: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12} sm={6}>
                  <TextField
                    fullWidth size="small" label="Location"
                    value={restaurantForm.location}
                    onChange={(e) => setRestaurantForm({ ...restaurantForm, location: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12}>
                  <TextField
                    fullWidth size="small" label="Description"
                    value={restaurantForm.description}
                    onChange={(e) => setRestaurantForm({ ...restaurantForm, description: e.target.value })}
                  />
                </Grid>
                <Grid item xs={12}>
                  <Button type="submit" variant="contained">Create Restaurant</Button>
                </Grid>
              </Grid>
            </Paper>
          </Grid>
          <Grid item xs={12} md={7}>
            <Paper sx={{ p: 2 }}>
              <Typography variant="h6" gutterBottom>Restaurants</Typography>
              {restaurants.map((restaurant) => (
                <Box key={restaurant.id} sx={{ py: 1, borderBottom: '1px solid #eee' }}>
                  <Typography fontWeight={600}>{restaurant.name}</Typography>
                  <Typography variant="body2" color="text.secondary">
                    {restaurant.hotel_name} · {restaurant.location || 'No location'} · Capacity {restaurant.capacity}
                  </Typography>
                </Box>
              ))}
            </Paper>
          </Grid>
        </Grid>
      )}
    </Container>
    </>
  );
};

export default RestaurantPOSPage;
