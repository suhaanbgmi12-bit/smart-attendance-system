import { useState, useEffect, useContext, createContext, useCallback } from 'react';
import { fetchCurrentUser } from '../services/authService';

const AuthContext = createContext(null);

/**
 * AuthProvider — manages verified JWT authentication state.
 * Validates persisted tokens against GET /api/auth/me on startup.
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const stored = localStorage.getItem('smartattend_user');
      const token = localStorage.getItem('smartattend_token');
      return stored && token ? JSON.parse(stored) : null;
    } catch {
      return null;
    }
  });

  const [role, setRole] = useState(() => {
    try {
      const stored = localStorage.getItem('smartattend_user');
      const token = localStorage.getItem('smartattend_token');
      return stored && token ? JSON.parse(stored).role : null;
    } catch {
      return null;
    }
  });

  const [loading, setLoading] = useState(() => !!localStorage.getItem('smartattend_token'));

  const syncLocalAuth = useCallback(() => {
    try {
      const stored = localStorage.getItem('smartattend_user');
      const token = localStorage.getItem('smartattend_token');
      if (stored && token) {
        const parsed = JSON.parse(stored);
        setUser(parsed);
        setRole(parsed.role || null);
      } else {
        setUser(null);
        setRole(null);
      }
    } catch {
      setUser(null);
      setRole(null);
    }
  }, []);

  useEffect(() => {
    syncLocalAuth();
    window.addEventListener('smartattend_auth_changed', syncLocalAuth);

    const token = localStorage.getItem('smartattend_token');
    if (token) {
      setLoading(true);
      fetchCurrentUser()
        .then((freshProfile) => {
          const merged = {
            ...freshProfile,
            token,
          };
          localStorage.setItem('smartattend_user', JSON.stringify(merged));
          setUser(merged);
          setRole(merged.role || null);
        })
        .catch(() => {
          localStorage.removeItem('smartattend_token');
          localStorage.removeItem('smartattend_user');
          setUser(null);
          setRole(null);
        })
        .finally(() => {
          setLoading(false);
        });
    } else {
      setLoading(false);
    }

    return () => {
      window.removeEventListener('smartattend_auth_changed', syncLocalAuth);
    };
  }, [syncLocalAuth]);

  const value = {
    user,
    role,
    loading,
    isAdmin: role === 'admin',
    isTeacher: role === 'teacher',
    isStudent: role === 'student',
    isAuthenticated: !!user,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
