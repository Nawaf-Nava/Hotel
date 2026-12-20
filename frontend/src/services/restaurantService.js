import { bookingsApi } from './api';

const BASE = '/restaurants';

const unwrapError = (error, fallback) => error.response?.data || fallback;
const unwrapData = (response) => response.data;
const unwrapList = (data) => (Array.isArray(data) ? data : data?.results || []);

/**
 * Restaurant, menu, table, inventory and POS order API calls.
 * All prices are calculated on the server; the client never sends totals.
 */
const restaurantService = {
  listRestaurants: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/restaurants/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load restaurants') };
    }
  },

  createRestaurant: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/restaurants/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to create restaurant') };
    }
  },

  updateRestaurant: async (id, payload) => {
    try {
      const response = await bookingsApi.patch(`${BASE}/restaurants/${id}/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to update restaurant') };
    }
  },

  deleteRestaurant: async (id) => {
    try {
      await bookingsApi.delete(`${BASE}/restaurants/${id}/`);
      return { success: true };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to delete restaurant') };
    }
  },

  getMenu: async (restaurantId) => {
    try {
      const response = await bookingsApi.get(`${BASE}/restaurants/${restaurantId}/menu/`);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load menu') };
    }
  },

  listCategories: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/menu-categories/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load menu categories') };
    }
  },

  createCategory: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/menu-categories/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to create menu category') };
    }
  },

  deleteCategory: async (id) => {
    try {
      await bookingsApi.delete(`${BASE}/menu-categories/${id}/`);
      return { success: true };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to delete menu category') };
    }
  },

  listMenuItems: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/menu-items/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load menu items') };
    }
  },

  createMenuItem: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/menu-items/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to create menu item') };
    }
  },

  updateMenuItem: async (id, payload) => {
    try {
      const response = await bookingsApi.patch(`${BASE}/menu-items/${id}/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to update menu item') };
    }
  },

  deleteMenuItem: async (id) => {
    try {
      await bookingsApi.delete(`${BASE}/menu-items/${id}/`);
      return { success: true };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to delete menu item') };
    }
  },

  listTables: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/tables/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load tables') };
    }
  },

  createTable: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/tables/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to create table') };
    }
  },

  listInventory: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/inventory/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load inventory') };
    }
  },

  updateInventory: async (id, payload) => {
    try {
      const response = await bookingsApi.patch(`${BASE}/inventory/${id}/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to update inventory') };
    }
  },

  listOrders: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/orders/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load orders') };
    }
  },

  createOrder: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/orders/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to create order') };
    }
  },

  updateOrderStatus: async (id, status, notes = '') => {
    try {
      const response = await bookingsApi.post(
        `${BASE}/orders/${id}/update_status/`,
        { status, notes },
      );
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to update order status') };
    }
  },

  chargeOrderToBooking: async (id, bookingId) => {
    try {
      const response = await bookingsApi.post(
        `${BASE}/orders/${id}/charge_to_booking/`,
        bookingId ? { booking: bookingId } : {},
      );
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to charge order to booking') };
    }
  },

  markOrderPaid: async (id, paymentMethod = 'cash', amount = undefined) => {
    try {
      // Allow callers to pass only the amount as the second argument.
      const secondIsAmount = paymentMethod !== null && paymentMethod !== undefined
        && paymentMethod !== '' && !Number.isNaN(Number(paymentMethod));
      if (secondIsAmount && (amount === undefined || amount === null)) {
        amount = paymentMethod;
        paymentMethod = 'cash';
      }
      const payload = { payment_method: paymentMethod };
      if (amount !== undefined && amount !== null && amount !== '') {
        payload.amount = String(amount);
      }
      const response = await bookingsApi.post(`${BASE}/orders/${id}/mark_paid/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to settle order') };
    }
  },

  deleteOrder: async (id) => {
    try {
      await bookingsApi.delete(`${BASE}/orders/${id}/`);
      return { success: true };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to delete order') };
    }
  },


  // Buffet sessions & seat reservations
  listBuffetSessions: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/buffet-sessions/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load buffet sessions') };
    }
  },

  createBuffetSession: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/buffet-sessions/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to create buffet session') };
    }
  },

  updateBuffetSession: async (id, payload) => {
    try {
      const response = await bookingsApi.patch(`${BASE}/buffet-sessions/${id}/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to update buffet session') };
    }
  },

  deleteBuffetSession: async (id) => {
    try {
      await bookingsApi.delete(`${BASE}/buffet-sessions/${id}/`);
      return { success: true };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to delete buffet session') };
    }
  },

  listBuffetBookings: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/buffet-bookings/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load buffet bookings') };
    }
  },

  createBuffetBooking: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/buffet-bookings/`, payload);
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to reserve buffet seats') };
    }
  },

  buffetBookingAction: async (id, action, payload = {}) => {
    try {
      const response = await bookingsApi.post(
        `${BASE}/buffet-bookings/${id}/${action}/`,
        payload,
      );
      return { success: true, data: unwrapData(response) };
    } catch (error) {
      return { success: false, error: unwrapError(error, `Failed to ${action.replace(/_/g, ' ')} buffet booking`) };
    }
  },

  getBuffetSessions: async (params = {}) => restaurantService.listBuffetSessions(params),
  getBuffetBookings: async (params = {}) => restaurantService.listBuffetBookings(params),

  // Aliases used by page components.
  getRestaurants: async (params = {}) => restaurantService.listRestaurants(params),
  getMenuItems: async (params = {}) => restaurantService.listMenuItems(params),
  getOrders: async (params = {}) => restaurantService.listOrders(params),
  getTables: async (params = {}) => restaurantService.listTables(params),
  getInventory: async (params = {}) => restaurantService.listInventory(params),
};

export default restaurantService;
