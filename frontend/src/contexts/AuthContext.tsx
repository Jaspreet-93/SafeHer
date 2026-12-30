import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { User } from '../types';
import { API_BASE_URL } from '../config/api';

interface AuthResponse {
  access_token: string;
  refresh_token: string;
  user_id: string;
  email: string;
  role: 'user' | 'org_admin' | 'coordinator' | 'admin';
  full_name: string;
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  isAuthenticated: boolean;
  loading: boolean;
  sessionNotice: string | null;
  clearSessionNotice: () => void;
  tryRefreshSession: () => Promise<string | null>;
  handleUnauthorized: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (data: any) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

function readCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

// Single-flight guard so React.StrictMode double-mounts never trigger parallel refresh rotation
let inflightRefreshPromise: Promise<string | null> | null = null;

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(localStorage.getItem('safeher_access_token'));
  const [loading, setLoading] = useState<boolean>(true);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);

  const clearLocalSession = useCallback((notice?: string) => {
    setUser(null);
    setToken(null);
    localStorage.removeItem('safeher_access_token');
    localStorage.removeItem('safeher_refresh_token');
    localStorage.removeItem('safeher_user');
    if (notice) setSessionNotice(notice);
  }, []);

  const tryRefreshSession = useCallback(async (): Promise<string | null> => {
    if (inflightRefreshPromise) return inflightRefreshPromise;
    const csrf = readCookie('safeher_csrf_token');
    if (!csrf) return null;

    inflightRefreshPromise = (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/auth/refresh`, {
          method: 'POST',
          credentials: 'include',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': csrf,
          },
          body: JSON.stringify({}),
        });
        if (!res.ok) return null;
        const data: AuthResponse = await res.json();
        const refreshedUser: User = {
          id: data.user_id,
          email: data.email,
          role: data.role,
        };
        setToken(data.access_token);
        setUser(refreshedUser);
        setSessionNotice(null);
        localStorage.setItem('safeher_access_token', data.access_token);
        localStorage.removeItem('safeher_refresh_token');
        localStorage.setItem('safeher_user', JSON.stringify(refreshedUser));
        return data.access_token;
      } catch {
        return null;
      } finally {
        inflightRefreshPromise = null;
      }
    })();

    return inflightRefreshPromise;
  }, []);

  const handleUnauthorized = useCallback(async () => {
    const refreshed = await tryRefreshSession();
    if (!refreshed) {
      clearLocalSession('Your session expired. Please sign in again.');
    }
  }, [tryRefreshSession, clearLocalSession]);

  // Validate stored access token on mount; silently refresh via httpOnly cookie or clear stale token
  useEffect(() => {
    let cancelled = false;
    const bootstrap = async () => {
      localStorage.removeItem('safeher_refresh_token');
      const storedToken = localStorage.getItem('safeher_access_token');
      const savedUser = localStorage.getItem('safeher_user');

      if (!storedToken) {
        if (!cancelled) setLoading(false);
        return;
      }

      if (savedUser) {
        try {
          setUser(JSON.parse(savedUser));
        } catch {
          localStorage.removeItem('safeher_user');
        }
      }

      try {
        const res = await fetch(`${API_BASE_URL}/users/me`, {
          headers: { Authorization: `Bearer ${storedToken}` },
        });
        if (cancelled) return;
        if (res.ok) {
          const me = await res.json();
          const verifiedUser: User = { id: me.id, email: me.email, role: me.role };
          setUser(verifiedUser);
          localStorage.setItem('safeher_user', JSON.stringify(verifiedUser));
        } else if (res.status === 401) {
          const refreshed = await tryRefreshSession();
          if (!cancelled && !refreshed) {
            clearLocalSession('Your previous session expired. Please sign in again.');
          }
        }
      } catch {
        // Network offline: keep cached state so offline SOS/outbox keeps working
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, [tryRefreshSession, clearLocalSession]);

  const login = async (email: string, password: string) => {
    const res = await fetch(`${API_BASE_URL}/auth/login`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.message || 'Authentication failed. Please verify credentials.');
    }

    const data: AuthResponse = await res.json();
    setToken(data.access_token);
    setSessionNotice(null);
    localStorage.setItem('safeher_access_token', data.access_token);
    // Refresh token is held in an httpOnly cookie set by the backend (never stored in localStorage)
    localStorage.removeItem('safeher_refresh_token');

    const loggedUser: User = {
      id: data.user_id,
      email: data.email,
      role: data.role,
    };
    setUser(loggedUser);
    localStorage.setItem('safeher_user', JSON.stringify(loggedUser));
  };

  const register = async (registerData: any) => {
    const res = await fetch(`${API_BASE_URL}/auth/register`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(registerData),
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.message || 'Registration failed. Please check your details.');
    }

    const data: AuthResponse = await res.json();
    setToken(data.access_token);
    setSessionNotice(null);
    localStorage.setItem('safeher_access_token', data.access_token);
    localStorage.removeItem('safeher_refresh_token');

    const newUser: User = {
      id: data.user_id,
      email: data.email,
      role: data.role,
    };
    setUser(newUser);
    localStorage.setItem('safeher_user', JSON.stringify(newUser));
  };

  const logout = async () => {
    const csrf = readCookie('safeher_csrf_token');
    fetch(`${API_BASE_URL}/auth/logout`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(csrf ? { 'X-CSRF-Token': csrf } : {}),
      },
      body: JSON.stringify({}),
    }).catch(() => {});

    clearLocalSession();
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: !!user,
        loading,
        sessionNotice,
        clearSessionNotice: () => setSessionNotice(null),
        tryRefreshSession,
        handleUnauthorized,
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

// eslint-disable-next-line react-refresh/only-export-components
export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
