import { bookingsApi } from './api';

const BASE = '/staff';

const unwrapError = (error, fallback) => error.response?.data || fallback;
const unwrapList = (data) => (Array.isArray(data) ? data : data?.results || []);

const crudResource = (path, label) => ({
  list: async (params = {}) => {
    try {
      const response = await bookingsApi.get(`${BASE}/${path}/`, { params });
      return { success: true, data: unwrapList(response.data) };
    } catch (error) {
      return { success: false, error: unwrapError(error, `Failed to load ${label}`) };
    }
  },
  create: async (payload) => {
    try {
      const response = await bookingsApi.post(`${BASE}/${path}/`, payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, `Failed to create ${label}`) };
    }
  },
  update: async (id, payload) => {
    try {
      const response = await bookingsApi.patch(`${BASE}/${path}/${id}/`, payload);
      return { success: true, data: response.data };
    } catch (error) {
      return { success: false, error: unwrapError(error, `Failed to update ${label}`) };
    }
  },
  delete: async (id) => {
    try {
      await bookingsApi.delete(`${BASE}/${path}/${id}/`);
      return { success: true };
    } catch (error) {
      return { success: false, error: unwrapError(error, `Failed to delete ${label}`) };
    }
  },
});

const staffService = {
  departments: crudResource('departments', 'departments'),
  positions: crudResource('positions', 'positions'),
  shifts: {
    ...crudResource('shifts', 'shifts'),
    delete: async (id) => {
      try {
        await bookingsApi.delete(`${BASE}/shifts/${id}/`);
        return { success: true };
      } catch (error) {
        return { success: false, error: unwrapError(error, 'Failed to delete shift') };
      }
    },
    checkIn: async (id) => {
      try {
        const response = await bookingsApi.post(`${BASE}/shifts/${id}/check_in/`, {});
        return { success: true, data: response.data };
      } catch (error) {
        return { success: false, error: unwrapError(error, 'Failed to check in') };
      }
    },
    checkOut: async (id) => {
      try {
        const response = await bookingsApi.post(`${BASE}/shifts/${id}/check_out/`, {});
        return { success: true, data: response.data };
      } catch (error) {
        return { success: false, error: unwrapError(error, 'Failed to check out') };
      }
    },
    updateStatus: async (id, status) => {
      try {
        const response = await bookingsApi.post(
          `${BASE}/shifts/${id}/update_status/`,
          { status },
        );
        return { success: true, data: response.data };
      } catch (error) {
        return { success: false, error: unwrapError(error, 'Failed to update shift status') };
      }
    },
  },

  // Aliases used by page components.
  getDepartments: async (params = {}) => staffService.departments.list(params),
  createDepartment: async (payload) => staffService.departments.create(payload),
  updateDepartment: async (id, payload) => staffService.departments.update(id, payload),
  deleteDepartment: async (id) => staffService.departments.delete(id),
  getPositions: async (params = {}) => staffService.positions.list(params),
  createPosition: async (payload) => staffService.positions.create(payload),
  updatePosition: async (id, payload) => staffService.positions.update(id, payload),
  deletePosition: async (id) => staffService.positions.delete(id),
  getShifts: async (params = {}) => staffService.shifts.list(params),
  createShift: async (payload) => staffService.shifts.create(payload),
  updateShift: async (id, payload) => staffService.shifts.update(id, payload),
  deleteShift: async (id) => staffService.shifts.delete(id),
  checkIn: async (id) => staffService.shifts.checkIn(id),
  checkOut: async (id) => staffService.shifts.checkOut(id),
  updateShiftStatus: async (id, status) => staffService.shifts.updateStatus(id, status),
};

export default staffService;
