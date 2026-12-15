"use client";

import React, { createContext, useContext, useState, useEffect, useSyncExternalStore } from 'react';
import { isAxiosError } from 'axios';
import { User } from '@/lib/api/types';
import { clearSession } from '@/lib/api/client';
import { authApi } from '@/lib/api/auth';
import { DemoLink } from '@/components/demo-link';
import { useRouter } from 'next/navigation';

export type WelcomePath = 'personal' | 'team' | 'member';

interface AuthContextType {
  welcomePath?: WelcomePath;
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  isReady: boolean;
  login: (email: string, password: string, welcome?: WelcomePath, verificationCode?: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const emptySubscribe = () => () => {};

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const isClient = useSyncExternalStore(emptySubscribe, () => true, () => false);
  const [welcomePath, setWelcomePath] = useState<WelcomePath>();
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(() =>
    typeof window !== 'undefined' && !!localStorage.getItem('workbench_session') && !localStorage.getItem('refresh_token')
  );
  const [unreachable, setUnreachable] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const router = useRouter();

  useEffect(() => {
    let active = true;
    if (localStorage.getItem('refresh_token')) clearSession();
    localStorage.removeItem('user_profile');
    localStorage.removeItem('workbench_system_notifications');
    const onSessionChange = (event: StorageEvent) => {
      if (event.key === 'workbench_account' || event.key === 'workbench_login' || event.key === null) window.location.reload();
    };
    window.addEventListener('storage', onSessionChange);
    localStorage.removeItem('access_token');
    const storedToken = localStorage.getItem('workbench_session');

    if (storedToken && localStorage.getItem('workbench_login')) {
      authApi.getCurrentUser()
        .then((currentUser) => {
          if (active) {
            setUser(currentUser);
          }
        })
        .catch((error: unknown) => {
          if (!active) return;
          if (!isAxiosError(error) || error.response?.status !== 401) {
            setUnreachable(true);
          } else {
            clearSession();
            localStorage.removeItem('user_profile');
            setUser(null);
          }
        })
        .finally(() => { if (active) setChecking(false); });
    } else if (storedToken) {
      clearSession();
      window.location.reload();
    }

    return () => {
      active = false;
      window.removeEventListener('storage', onSessionChange);
    };
  }, []);

  const login = async (email: string, password: string, welcome?: WelcomePath, verificationCode?: string) => {
    setIsLoading(true);
    try {
      await authApi.login(email, password, verificationCode);
      const currentUser = await authApi.getCurrentUser();
      setWelcomePath(welcome);
      setUser(currentUser);
      localStorage.setItem('workbench_account', currentUser.id);
      router.replace(welcome ? '/welcome' : '/agents');
    } finally {
      setIsLoading(false);
    }
  };

  const logout = async () => {
    setIsLoading(true);
    try {
      await authApi.logout();
    } catch {
      // Ignore network errors on logout
    } finally {
      clearSession();
      localStorage.removeItem('user_profile');
      setWelcomePath(undefined);
      setUser(null);
      setIsLoading(false);
      router.push('/auth/login');
    }
  };

  if (isClient && unreachable) {
    return <main className="m-auto p-6 text-center space-y-4">
      <h1 className="wb-title">Workspace unavailable</h1>
      <p role="alert">Could not verify your session. Check the API connection and try again.</p>
      <button className="wb-button wb-primary" onClick={() => window.location.reload()}>Try again</button>
      <button className="wb-button ml-2" onClick={() => {
        clearSession();
        window.location.replace("/auth/login");
      }}>Forget session on this device</button>
      <div><DemoLink/></div>
    </main>;
  }

  return (
    <AuthContext.Provider
      value={{
        user: isClient ? user : null,
        isAuthenticated: isClient && !!user,
        isLoading,
        isReady: isClient && !checking,
        welcomePath,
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
