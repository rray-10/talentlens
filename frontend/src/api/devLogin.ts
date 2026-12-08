// 測試用快速登入（只限開發，上線前移除）。對應 backend/features/auth/dev_login.py
import { apiRequest } from './client';

export type QuickLoginRole = 'admin' | 'recruiter' | 'manager';

export const devLoginApi = {
  quickLogin(role: QuickLoginRole): Promise<{ user: { role: QuickLoginRole } }> {
    return apiRequest<{ user: { role: QuickLoginRole } }>(`/dev/quick-login/${role}`, { method: 'POST' });
  },
};
