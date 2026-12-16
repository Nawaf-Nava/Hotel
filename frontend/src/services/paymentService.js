import { bookingsApi } from './api';

export const paymentService = {
  /**
   * Online payment creation is intentionally disabled until a trusted provider is configured.
   */
  create: async () => ({
    success: false,
    error: {
      message: 'Online payments are unavailable until a payment provider is configured.',
    },
  }),

  /**
   * Get payment history for a booking.
   */
  getByBooking: async (bookingId) => {
    try {
      const response = await bookingsApi.get(`/payments/payments/?booking=${bookingId}`);
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || { message: 'Failed to fetch payments' },
      };
    }
  },
};

export default paymentService;
