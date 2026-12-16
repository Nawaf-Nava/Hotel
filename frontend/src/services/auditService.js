import { bookingsApi } from './api';

const auditService = {
  getAuditLogs: async (params = {}) => auditService.list(params),

  list: async (params = {}) => {
    try {
      const response = await bookingsApi.get('/audit-logs/', { params });
      const data = response.data;
      return { success: true, data: Array.isArray(data) ? data : data?.results || [] };
    } catch (error) {
      return { success: false, error: error.response?.data || 'Failed to load audit logs' };
    }
  },
};

export default auditService;
