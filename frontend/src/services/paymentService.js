import { bookingsApi } from './api';

export const paymentService = {
  /**
   * Create a payment intent for a booking.
   * The backend keeps it pending until a trusted processor confirms settlement.
   */
  create: async (paymentData) => {
    try {
      const response = await bookingsApi.post('/payments/payments/', {
        booking: paymentData.booking_id,
        amount: paymentData.amount,
        description: paymentData.payment_type === 'additional'
          ? 'Additional payment for booking modification'
          : 'Booking payment',
      });

      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || { message: 'Payment request could not be created' },
      };
    }
  },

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
