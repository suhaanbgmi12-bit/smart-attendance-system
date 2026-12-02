import { signOut } from 'firebase/auth';
import { auth } from '../firebase';
import api from './api';

/**
 * Sign in dynamically using ID and password verified strictly by the backend.
 * Returns user object with signed HS256 JWT.
 */
export const loginDynamic = async (id, password) => {
  const trimmedId = (id || '').trim();
  const trimmedPass = (password || '').trim();

  if (!trimmedId) throw new Error('Please enter your ID / Registration Number');
  if (!trimmedPass) throw new Error('Please enter your password');

  try {
    const res = await api.post('/auth/login-dynamic', {
      id: trimmedId,
      password: trimmedPass,
    });
    const user = res.data;
    if (!user?.token) {
      throw new Error('Authentication server did not return a valid session token.');
    }
    localStorage.setItem('smartattend_token', user.token);
    localStorage.setItem('smartattend_user', JSON.stringify(user));
    window.dispatchEvent(new Event('smartattend_auth_changed'));
    return user;
  } catch (err) {
    const detail = err.response?.data?.detail;
    if (detail) {
      throw new Error(detail);
    }
    if (err.response?.status === 500 || err.code === 'ERR_NETWORK') {
      throw new Error(
        'Cannot reach backend server (500). Please ensure the FastAPI backend is running on port 8000.'
      );
    }
    throw new Error(err.message || 'Authentication failed. Please check your credentials.');
  }
};

/**
 * Verify current JWT session against backend and return fresh user profile.
 */
export const fetchCurrentUser = async () => {
  const res = await api.get('/auth/me');
  return res.data;
};

/**
 * Sign out and clear all local auth state.
 */
export const logoutUser = async () => {
  localStorage.removeItem('smartattend_token');
  localStorage.removeItem('smartattend_user');
  window.dispatchEvent(new Event('smartattend_auth_changed'));
  try {
    await signOut(auth);
  } catch {
    // Firebase sign-out not required in backend JWT mode
  }
};
