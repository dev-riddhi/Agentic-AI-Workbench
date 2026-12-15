import { apiClient, browserSession, clearSession, saveSession, sessionLock } from './client';
import { TokenResponse, User } from './types';

export const authApi = {
  login: (email: string, password: string, verification_code?: string) => sessionLock(async () => {
    const { data } = await browserSession.post<TokenResponse>('login', { email, password, verification_code });
    localStorage.setItem('workbench_login', data.session_marker);
    saveSession(data);
  }),

  getCurrentUser: async (): Promise<User> => {
    const response = await apiClient.get<User>('/users/me');
    return response.data;
  },

  logout: () => sessionLock(async () => {
    const marker = localStorage.getItem('workbench_session');
    try {
      if (marker) await browserSession.post('logout', {}, { headers: { 'X-Workbench-Session': marker } });
    } finally {
      clearSession();
    }
  }),
};
