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


  getInvoicesByBooking: async (bookingId) => {
    try {
      const response = await bookingsApi.get('/payments/invoices/', {
        params: { booking: bookingId },
      });
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || { message: 'Failed to fetch booking invoices' },
      };
    }
  },

  generateInvoice: async (bookingId) => {
    try {
      const response = await bookingsApi.post('/payments/invoices/generate/', {
        booking_id: bookingId,
        include_service_charges: true,
      });
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || { message: 'Failed to generate invoice' },
      };
    }
  },

  sendInvoiceEmail: async (invoiceId) => {
    try {
      const response = await bookingsApi.post(`/payments/invoices/${invoiceId}/send_email/`);
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || { message: 'Failed to send invoice email' },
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

  createManual: async (data) => {
    try {
      const response = await bookingsApi.post('/payments/payments/', data);
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || { message: 'Failed to create manual payment record' },
      };
    }
  },

  process: async (paymentId) => {
    try {
      const response = await bookingsApi.post(`/payments/payments/${paymentId}/process/`, {});
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || { message: 'Failed to confirm payment' },
      };
    }
  },

  refund: async (paymentId, data) => {
    try {
      const response = await bookingsApi.post(`/payments/payments/${paymentId}/refund/`, data);
      return { success: true, data: response.data };
    } catch (error) {
      return {
        success: false,
        error: error.response?.data || { message: 'Failed to record refund' },
      };
    }
  },
};

export default paymentService;
