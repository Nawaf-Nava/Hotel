import api from './api';

/**
 * Pricing Service
 * API calls for pricing management
 */
const pricingService = {
  // Room Type Pricing
  getRoomTypePricing: async (params = {}) => {
    try {
      const response = await api.get('/room-type-pricing/', { params });
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to fetch room type pricing',
      };
    }
  },

  createRoomTypePricing: async (data) => {
    try {
      const response = await api.post('/room-type-pricing/', data);
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to create room type pricing',
      };
    }
  },

  updateRoomTypePricing: async (id, data) => {
    try {
      const response = await api.put(`/room-type-pricing/${id}/`, data);
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to update room type pricing',
      };
    }
  },

  deleteRoomTypePricing: async (id) => {
    try {
      await api.delete(`/room-type-pricing/${id}/`);
      return { success: true };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to delete room type pricing',
      };
    }
  },

  // Seasonal Pricing
  getSeasonalPricing: async (params = {}) => {
    try {
      const response = await api.get('/seasonal-pricing/', { params });
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to fetch seasonal pricing',
      };
    }
  },

  createSeasonalPricing: async (data) => {
    try {
      const response = await api.post('/seasonal-pricing/', data);
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to create seasonal pricing',
      };
    }
  },

  updateSeasonalPricing: async (id, data) => {
    try {
      const response = await api.put(`/seasonal-pricing/${id}/`, data);
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to update seasonal pricing',
      };
    }
  },

  deleteSeasonalPricing: async (id) => {
    try {
      await api.delete(`/seasonal-pricing/${id}/`);
      return { success: true };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to delete seasonal pricing',
      };
    }
  },

  // Promotions (Promo Codes API)
  getPromoCodes: async (params = {}) => {
    try {
      const response = await api.get('/promo-codes/', { params });
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to fetch promotions',
      };
    }
  },

  createPromoCode: async (data) => {
    try {
      const response = await api.post('/promo-codes/', data);
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to create promotion',
      };
    }
  },

  updatePromoCode: async (id, data) => {
    try {
      const response = await api.patch(`/promo-codes/${id}/`, data);
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to update promotion',
      };
    }
  },

  deletePromoCode: async (id) => {
    try {
      await api.delete(`/promo-codes/${id}/`);
      return { success: true };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to delete promotion',
      };
    }
  },

  // Price Calculation
  calculatePrice: async (data) => {
    try {
      const response = await api.post('/pricing/calculate/', data);
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || 'Failed to calculate price',
      };
    }
  },
};

export default pricingService;
