/** Shared API and media URL configuration.
 * Empty VITE_API_BASE_URL uses same-origin routes (Vite proxy in development,
 * nginx proxy in the container deployment).
 */
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

export const getMediaUrl = (value) => {
  if (!value) return '';
  if (/^(https?:)?\/\//i.test(value) || value.startsWith('data:')) return value;
  return `${API_BASE_URL}${value.startsWith('/') ? '' : '/'}${value}`;
};
