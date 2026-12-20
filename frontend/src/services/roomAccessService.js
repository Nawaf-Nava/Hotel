import { bookingsApi } from './api';

const BASE = '/room-access';

const unwrapError = (error, fallback) => error.response?.data || fallback;
const unwrapList = (data) => (Array.isArray(data) ? data : data?.results || []);

/**
 * Smart-lock and room-access credential API.
 * Lock credentials are issued and revoked server-side; the client only sends
 * booking/room identifiers and optional validity windows.
 */
const roomAccessService = {
  listLocks: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/locks/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load smart locks') };
    }
  },

  createLock: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/locks/`, payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to create smart lock') };
    }
  },

  updateLock: async (id, payload) => {
    try {
      const response = await bookingsApi.patch(`${BASE}/locks/${id}/`, payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to update smart lock') };
    }
  },

  deleteLock: async (id) => {
    try {
      await bookingsApi.delete(`${BASE}/locks/${id}/`);
      return { success: true };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to delete smart lock') };
    }
  },

  syncLock: async (id) => {
    try {
      const response = await bookingsApi.post(`${BASE}/locks/${id}/sync/`, {});
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to sync smart lock') };
    }
  },

  unlockLock: async (id, credentialId = null) => {
    try {
      const payload = credentialId ? { credential: credentialId } : {};
      const response = await bookingsApi.post(`${BASE}/locks/${id}/unlock/`, payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to unlock smart lock') };
    }
  },

  listCredentials: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/credentials/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load access credentials') };
    }
  },

  issueCredential: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/credentials/issue/`, payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to issue access credential') };
    }
  },

  revokeCredential: async (id, reason = '') => {
    try {
      const response = await bookingsApi.post(
        `${BASE}/credentials/${id}/revoke/`,
        reason ? { reason } : {},
      );
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to revoke access credential') };
    }
  },

  rotateCredential: async (id) => {
    try {
      const response = await bookingsApi.post(`${BASE}/credentials/${id}/rotate/`, {});
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to rotate access credential') };
    }
  },

  getMyCredentials: async () => {
    try {
      const response = await bookingsApi.get(`${BASE}/credentials/mine/`);
      const data = response.data;
      return { success: true, data: Array.isArray(data) ? data : data?.results || [] };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load your access codes') };
    }
  },

  listEvents: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/events/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to load lock events') };
    }
  },

  recordEvent: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/events/record/`, payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, 'Failed to record lock event') };
    }
  },
};

export default roomAccessService;
