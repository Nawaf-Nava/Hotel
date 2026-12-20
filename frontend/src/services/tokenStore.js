// Access tokens stay in memory and are never persisted in browser storage.
let accessToken = null;
let refreshPromise = null;

export const getAccessToken = () => accessToken;
export const setAccessToken = (token) => {
  accessToken = token || null;
};
export const clearAccessToken = () => {
  accessToken = null;
};

export const refreshAccessToken = (request) => {
  if (!refreshPromise) {
    refreshPromise = Promise.resolve()
      .then(request)
      .finally(() => { refreshPromise = null; });
  }
  return refreshPromise;
};
