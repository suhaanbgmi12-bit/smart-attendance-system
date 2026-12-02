import axios from 'axios';
import { auth } from '../firebase';

// Configure API base URL from environment (Vercel -> AWS API Gateway, local -> Vite /api proxy)
const rawBaseUrl = import.meta.env.VITE_API_BASE_URL;
export const API_BASE_URL = (rawBaseUrl && rawBaseUrl.trim() ? rawBaseUrl.trim() : '/api').replace(/\/+$/, '');

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45000, // Accommodates AWS Lambda cold start on AI endpoints
  headers: {
    'Content-Type': 'application/json',
  },
});

// Attach signed JWT (or Firebase ID token) to every outgoing request
api.interceptors.request.use(
  async (config) => {
    let token = localStorage.getItem('smartattend_token');
    if (!token) {
      try {
        const currentUser = auth.currentUser;
        if (currentUser) {
          token = await currentUser.getIdToken();
        }
      } catch {
        // Firebase client auth not active
      }
    }
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    if (config.data instanceof FormData) {
      if (typeof config.headers?.delete === 'function') {
        config.headers.delete('Content-Type');
      } else if (config.headers) {
        delete config.headers['Content-Type'];
      }
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Handle expired/invalid tokens without breaking login error display
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status;
    const reqUrl = error.config?.url || '';
    const isAuthAttempt = reqUrl.includes('/auth/login');

    if (status === 401 && !isAuthAttempt) {
      localStorage.removeItem('smartattend_token');
      localStorage.removeItem('smartattend_user');
      window.dispatchEvent(new Event('smartattend_auth_changed'));
      if (window.location.pathname !== '/login') {
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

export default api;
