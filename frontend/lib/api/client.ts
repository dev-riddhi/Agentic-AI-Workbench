import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';

import type { TokenResponse } from './types';

function apiBase() {
  const configured = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
  if (typeof window === 'undefined' || configured.startsWith('/')) return configured;
  const url = new URL(configured);
  const loopback = ['127.0.0.1', 'localhost'];
  if (loopback.includes(url.hostname) && loopback.includes(window.location.hostname)) {
    url.hostname = window.location.hostname;
  }
  return url.toString().replace(/\/$/, '');
}

const API_BASE_URL = apiBase();
export const browserSession = axios.create({
  baseURL: API_BASE_URL + '/users/session',
  headers: { 'X-Workbench': 'console' },
  withCredentials: true,
  timeout: 15000,
});

export function saveSession(tokens: TokenResponse) {
  localStorage.setItem('workbench_session', tokens.session_marker);
  localStorage.setItem('access_token', tokens.access_token);
}

export function clearSession() {
  localStorage.removeItem('workbench_login');
  localStorage.removeItem('workbench_session');
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('workbench_account');
}

export async function sessionLock(action: () => Promise<void>): Promise<void> {
  if (navigator.locks) await navigator.locks.request('workbench-session', action);
  else await action();
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
});

type SessionRequest = InternalAxiosRequestConfig & { _retry?: boolean; _session?: string | null };

// Request interceptor: attach access token and handle FormData boundary
apiClient.interceptors.request.use(
  (config: SessionRequest) => {
    if (typeof window !== 'undefined') {
      const token = localStorage.getItem('access_token');
      config._session = localStorage.getItem('workbench_login');
      if (token && config.headers) {
        config.headers.Authorization = `Bearer ${token}`;
      }
    }
    // Delete Content-Type for FormData so Axios/browser sets multipart/form-data with boundary
    if (typeof FormData !== 'undefined' && config.data instanceof FormData && config.headers) {
      if (typeof config.headers.delete === 'function') {
        config.headers.delete('content-type');
        config.headers.delete('Content-Type');
      }
      delete config.headers['content-type'];
      delete config.headers['Content-Type'];
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Only replay a request in the login that sent it. Another tab may have rotated first.
apiClient.interceptors.response.use(
  response => response,
  async (error: AxiosError) => {
    const original = error.config as SessionRequest | undefined;
    if (!original || original._retry || error.response?.status !== 401 || typeof window === 'undefined') {
      throw error;
    }
    original._retry = true;
    window.dispatchEvent(new CustomEvent('auth:token-refreshing', { detail: true }));
    try {
      await sessionLock(async () => {
        const marker = localStorage.getItem('workbench_session');
        if (!marker || !original._session || original._session !== localStorage.getItem('workbench_login')) {
          throw error;
        }
        if (original.headers.Authorization !== `Bearer ${localStorage.getItem('access_token')}`) return;
        try {
          const response = await browserSession.post<TokenResponse>('refresh', {}, {
            headers: { 'X-Workbench-Session': marker },
          });
          if (localStorage.getItem('workbench_session') !== marker) throw error;
          saveSession(response.data);
        } catch (failure) {
          if (axios.isAxiosError(failure) && failure.response?.status === 401 &&
              localStorage.getItem('workbench_session') === marker) {
            clearSession();
            window.location.replace('/auth/login');
          }
          throw failure;
        }
      });
      if (original._session !== localStorage.getItem('workbench_login')) throw error;
      return apiClient(original);
    } finally {
      window.dispatchEvent(new CustomEvent('auth:token-refreshing', { detail: false }));
    }
  }
);
