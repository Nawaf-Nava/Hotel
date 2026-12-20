import { bookingsApi } from './api';

const BASE = '/guest-services/requests';

const unwrapError = (error, fallback) => error.response?.data || fallback;

const guestServiceService = {
  list: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/`, { params });
      const data = response.data;
      return { success: true, data: Array.isArray(data) ? data : data?.results || [] };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load service requests') };
    }
  },

  create: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/`, payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to create service request') };
    }
  },

  update: async (id, payload) => {
    try {
      const response = await bookingsApi.patch(`${BASE}/${id}/`, payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to update service request') };
    }
  },

  updateStatus: async (id, status, notes = '') => {
    try {
      const response = await bookingsApi.post(
        `${BASE}/${id}/update_status/`,
        { status, notes },
      );
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to update status') };
    }
  },

  assign: async (id, assignedStaff) => {
    try {
      const response = await bookingsApi.post(
        `${BASE}/${id}/assign/`,
        { assigned_staff: assignedStaff },
      );
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to assign request') };
    }
  },

  cancel: async (id) => {
    try {
      const response = await bookingsApi.post(`${BASE}/${id}/cancel/`, {});
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to cancel request') };
    }
  },

  chargeToBooking: async (id) => {
    try {
      const response = await bookingsApi.post(`${BASE}/${id}/charge_to_booking/`, {});
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to charge request to booking') };
    }
  },

  delete: async (id) => {
    try {
      await bookingsApi.delete(`${BASE}/${id}/`);
      return { success: true };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to delete service request') };
    }
  },


  // ===== Facilities (jacuzzi, spa, transport, entertainment...) =====
  listFacilities: async (params = {}) => {
    try {
      const response = await bookingsApi.get('/guest-services/facilities/', { params });
      const data = response.data;
      return { success: true, data: Array.isArray(data) ? data : data?.results || [] };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load facilities') };
    }
  },

  createFacility: async (payload) => {
    try {
      const response = await bookingsApi.post('/guest-services/facilities/', payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to create facility') };
    }
  },

  updateFacility: async (id, payload) => {
    try {
      const response = await bookingsApi.patch(`/guest-services/facilities/${id}/`, payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to update facility') };
    }
  },

  deleteFacility: async (id) => {
    try {
      await bookingsApi.delete(`/guest-services/facilities/${id}/`);
      return { success: true };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to delete facility') };
    }
  },

  listFacilityBookings: async (params = {}) => {
    try {
      const response = await bookingsApi.get('/guest-services/facility-bookings/', { params });
      const data = response.data;
      return { success: true, data: Array.isArray(data) ? data : data?.results || [] };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load facility bookings') };
    }
  },

  createFacilityBooking: async (payload) => {
    try {
      const response = await bookingsApi.post('/guest-services/facility-bookings/', payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to book facility') };
    }
  },

  facilityBookingAction: async (id, action, payload = {}) => {
    try {
      const response = await bookingsApi.post(
        `/guest-services/facility-bookings/${id}/${action}/`,
        payload,
      );
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, `Failed to ${action.replace(/_/g, ' ')} facility booking`) };
    }
  },

  checkFacilityAvailability: async (params) => {
    try {
      const response = await bookingsApi.get('/guest-services/facility-bookings/availability/', { params });
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to check availability') };
    }
  },

  // ===== Laundry =====
  listLaundryPrices: async (params = {}) => {
    try {
      const response = await bookingsApi.get('/guest-services/laundry-prices/', { params });
      const data = response.data;
      return { success: true, data: Array.isArray(data) ? data : data?.results || [] };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load laundry price list') };
    }
  },

  createLaundryPrice: async (payload) => {
    try {
      const response = await bookingsApi.post('/guest-services/laundry-prices/', payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to create laundry price') };
    }
  },

  updateLaundryPrice: async (id, payload) => {
    try {
      const response = await bookingsApi.patch(`/guest-services/laundry-prices/${id}/`, payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to update laundry price') };
    }
  },

  deleteLaundryPrice: async (id) => {
    try {
      await bookingsApi.delete(`/guest-services/laundry-prices/${id}/`);
      return { success: true };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to delete laundry price') };
    }
  },

  listLaundryOrders: async (params = {}) => {
    try {
      const response = await bookingsApi.get('/guest-services/laundry-orders/', { params });
      const data = response.data;
      return { success: true, data: Array.isArray(data) ? data : data?.results || [] };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load laundry orders') };
    }
  },

  createLaundryOrder: async (payload) => {
    try {
      const response = await bookingsApi.post('/guest-services/laundry-orders/', payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to place laundry order') };
    }
  },

  laundryOrderAction: async (id, action, payload = {}) => {
    try {
      const response = await bookingsApi.post(
        `/guest-services/laundry-orders/${id}/${action}/`,
        payload,
      );
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, `Failed to ${action.replace(/_/g, ' ')} laundry order`) };
    }
  },

  deleteLaundryOrder: async (id) => {
    try {
      await bookingsApi.delete(`/guest-services/laundry-orders/${id}/`);
      return { success: true };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to delete laundry order') };
    }
  },

  // Aliases used by page components.
  getRequests: async (params = {}) => guestServiceService.list(params),
  createRequest: async (payload) => guestServiceService.create(payload),
  updateRequest: async (id, payload) => guestServiceService.update(id, payload),
  getAvailableServices: async (params = { is_active: 'true' }) => {
    try {
      const response = await bookingsApi.get('/hotels/ancillary-services/', { params });
      const data = response.data;
      return { success: true, data: Array.isArray(data) ? data : data?.results || [] };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load services') };
    }
  },
};

export default guestServiceService;
