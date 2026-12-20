import { bookingsApi } from './api';

const ALERTS_BASE = '/security-alerts';

const unwrapError = (error, fallback) => error.response?.data || fallback;
const unwrapList = (data) => (Array.isArray(data) ? data : data?.results || []);

/**
 * Security alert and monitoring API for managers and administrators.
 */
const securityService = {
  listAlerts: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${ALERTS_BASE}/`, { params });
      return { success: true, data: unwrapList(response.data), raw: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load security alerts') };
    }
  },

  getUnacknowledgedCount: async () => {
    try {
      const response = await bookingsApi.get(`${ALERTS_BASE}/unacknowledged_count/`);
      return { success: true, data: response.data?.unacknowledged_count ?? 0 };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load alert count') };
    }
  },

  acknowledgeAlert: async (id) => {
    try {
      const response = await bookingsApi.post(`${ALERTS_BASE}/${id}/acknowledge/`, {});
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to acknowledge alert') };
    }
  },

  getMonitoringOverview: async () => {
    try {
      const response = await bookingsApi.get('/monitoring/overview/');
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load monitoring overview') };
    }
  },
};

export default securityService;
