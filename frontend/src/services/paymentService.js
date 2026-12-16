import { bookingsApi } from './api';

export const paymentService = {
  /**
   * Create a payment intent for a booking.
   * The backend keeps it pending until a trusted processor confirms settlement.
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
