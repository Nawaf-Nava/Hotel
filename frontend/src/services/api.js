import axios from 'axios';
import { API_BASE_URL } from './apiConfig';
import { clearAccessToken, getAccessToken, refreshAccessToken, setAccessToken } from './tokenStore';

// Create axios instance with default config for hotels API
const api = axios.create({
  baseURL: `${API_BASE_URL}/api/hotels`,
  headers: {
    'Content-Type': 'application/json',
  },
  withCredentials: true,
});

// Create axios instance for bookings API
const bookingsApi = axios.create({
  baseURL: `${API_BASE_URL}/api`,
  headers: {
    'Content-Type': 'application/json',
  },
  withCredentials: true,
});

// Request interceptor to add auth token
const addAuthToken = (config) => {
  const token = getAccessToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
};

// Response interceptor to handle token refresh
const handleTokenRefresh = async (error) => {
  const originalRequest = error.config;

  if (error.response?.status === 401 && !originalRequest._retry && originalRequest.headers?.Authorization) {
    originalRequest._retry = true;

    try {
      const response = await refreshAccessToken(() => axios.post(
        `${API_BASE_URL}/auth/token/refresh/`, {}, { withCredentials: true },
      ));
      const { access } = response.data;
      setAccessToken(access);
      originalRequest.headers.Authorization = `Bearer ${access}`;

      return axios(originalRequest);
    } catch (refreshError) {
      clearAccessToken();
      // Notify the auth context so in-memory state is cleared as well.
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('auth:logout'));
      }
      return Promise.reject(refreshError);
    }
  }

  return Promise.reject(error);
};

// Apply interceptors
api.interceptors.request.use(addAuthToken, (error) => Promise.reject(error));
api.interceptors.response.use((response) => response, handleTokenRefresh);

bookingsApi.interceptors.request.use(addAuthToken, (error) => Promise.reject(error));
bookingsApi.interceptors.response.use((response) => response, handleTokenRefresh);

export { api, bookingsApi, API_BASE_URL };
export default api;
