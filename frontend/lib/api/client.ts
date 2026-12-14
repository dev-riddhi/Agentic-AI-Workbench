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

export const API_BASE_URL = apiBase();
export const browserSession = axios.create({
  baseURL: API_BASE_URL + '/users/session',
  headers: { 'X-Workbench': 'console' },
  withCredentials: true,
  timeout: 15000,
});

// Bearer credentials stay in this tab's memory. Markers alone cannot restore a session.
let access: { token: string; marker: string; login: string; until: number } | undefined;

export function saveSession(tokens: TokenResponse) {
  const login = localStorage.getItem('workbench_login');
  if (!login) throw new Error('Session changed');
  access = { login, token: tokens.access_token, marker: tokens.session_marker,
    until: Date.now() + Math.max(tokens.expires_in - 10, 0) * 1000 };
  localStorage.setItem('workbench_session', tokens.session_marker);
  localStorage.removeItem('access_token');
}

export function clearSession() {
  access = undefined;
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

export async function accessToken(): Promise<string | undefined> {
  const login = localStorage.getItem('workbench_login');
  if (!login || !localStorage.getItem('workbench_session')) return;
  if (access && access.login !== login) throw new Error('Account changed. Reload this page.');
  const ready = () => access?.login === login && access.marker === localStorage.getItem('workbench_session')
    && Date.now() < access.until;
  if (!ready()) await sessionLock(async () => {
    const marker = localStorage.getItem('workbench_session');
    if (!marker || login !== localStorage.getItem('workbench_login')) throw new Error('Session changed');
    if (ready()) return;
    try {
      const { data } = await browserSession.post<TokenResponse>('resume', {}, {
        headers: { 'X-Workbench-Session': marker },
      });
      if (marker !== localStorage.getItem('workbench_session') || login !== localStorage.getItem('workbench_login')) {
        throw new Error('Session changed');
      }
      saveSession(data);
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 401 &&
          marker === localStorage.getItem('workbench_session') && login === localStorage.getItem('workbench_login')) {
        clearSession();
        window.location.replace('/auth/login');
      }
      throw error;
    }
  });
  if (!ready()) throw new Error('Session changed');
  return access?.token;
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
  async (config: SessionRequest) => {
    if (typeof window !== 'undefined') {
      const login = localStorage.getItem('workbench_login');
      if (config._retry && config._session !== login) throw new Error('Session changed');
      config._session = login;
      const token = await accessToken();
      if (login !== localStorage.getItem('workbench_login')) throw new Error('Session changed');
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
        if (marker !== access?.marker || original.headers.Authorization !== `Bearer ${access.token}`) return;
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
