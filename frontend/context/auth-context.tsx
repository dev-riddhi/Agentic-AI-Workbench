"use client";

import React, { createContext, useContext, useState, useEffect, useSyncExternalStore } from 'react';
import { User } from '@/lib/api/types';
import { authApi } from '@/lib/api/auth';
import { useRouter } from 'next/navigation';

interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  isReady: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const emptySubscribe = () => () => {};

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const isClient = useSyncExternalStore(emptySubscribe, () => true, () => false);
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(() =>
    typeof window !== 'undefined' && !!localStorage.getItem('access_token')
  );
  const [isLoading, setIsLoading] = useState(false);
  const router = useRouter();

  useEffect(() => {
    let active = true;
    localStorage.removeItem('user_profile');
    localStorage.removeItem('workbench_system_notifications');
    const onSessionChange = (event: StorageEvent) => {
      if (event.key === 'workbench_account' || event.key === null) window.location.reload();
    };
    window.addEventListener('storage', onSessionChange);
    const storedToken = localStorage.getItem('access_token');

    if (storedToken) {
      authApi.getCurrentUser()
        .then((currentUser) => {
          if (active) {
            setUser(currentUser);
          }
        })
        .catch(() => {
          // Token is invalid/expired
          if (active) {
            localStorage.removeItem('access_token');
            localStorage.removeItem('refresh_token');
            localStorage.removeItem('user_profile');
            setUser(null);
          }
        })
        .finally(() => { if (active) setChecking(false); });
    }

    return () => {
      active = false;
      window.removeEventListener('storage', onSessionChange);
    };
  }, []);

  const login = async (email: string, password: string) => {
    setIsLoading(true);
    try {
      const tokenData = await authApi.login(email, password);
      localStorage.setItem('access_token', tokenData.access_token);
      localStorage.setItem('refresh_token', tokenData.refresh_token);

      const currentUser = await authApi.getCurrentUser();
      setUser(currentUser);
      localStorage.setItem('workbench_account', currentUser.id);
      router.push('/agents');
    } finally {
      setIsLoading(false);
    }
  };

  const logout = async () => {
    setIsLoading(true);
    try {
      const refreshToken = localStorage.getItem('refresh_token');
      if (refreshToken) {
        await authApi.logout(refreshToken);
      }
    } catch {
      // Ignore network errors on logout
    } finally {
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
      localStorage.removeItem('user_profile');
      setUser(null);
      setIsLoading(false);
      localStorage.removeItem('workbench_account');
      router.push('/auth/login');
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user: isClient ? user : null,
        isAuthenticated: isClient && !!user,
        isLoading,
        isReady: isClient && !checking,
        login,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
