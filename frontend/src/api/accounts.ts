// 帳號管理 API（P06，只有系統管理員）。對應 backend/features/accounts/router.py
import { apiRequest } from './client';

export type AccountRole = 'admin' | 'recruiter' | 'manager';

export interface Account {
  id: number;
  name: string;
  email: string;
  role: AccountRole;
  /** 部門名稱（顯示用） */
  department: string | null;
  department_id: number | null;
  is_active: boolean;
  /** 目前是否因連續登入失敗而鎖定 */
  is_locked: boolean;
  /** 台北時間字串 'YYYY-MM-DD HH:MM:SS'，尚未登入過為 null */
  last_login_at: string | null;
}

export interface AccountInput {
  name: string;
  email: string;
  role: AccountRole;
  /** 用人主管必填，其他角色為 null */
  department_id: number | null;
}

/** 新增與重設密碼的回應：initial_password 只會出現這一次 */
export interface IssuedAccount {
  user: Account;
  initial_password: string;
}

interface AccountResponse {
  user: Account;
}

export const accountsApi = {
  list(): Promise<{ items: Account[] }> {
    return apiRequest<{ items: Account[] }>('/admin/accounts');
  },

  create(input: AccountInput): Promise<IssuedAccount> {
    return apiRequest<IssuedAccount>('/admin/accounts', { method: 'POST', body: input });
  },

  update(id: number, input: AccountInput): Promise<AccountResponse> {
    return apiRequest<AccountResponse>(`/admin/accounts/${id}`, { method: 'PATCH', body: input });
  },

  disable(id: number): Promise<AccountResponse> {
    return apiRequest<AccountResponse>(`/admin/accounts/${id}/disable`, { method: 'POST' });
  },

  enable(id: number): Promise<AccountResponse> {
    return apiRequest<AccountResponse>(`/admin/accounts/${id}/enable`, { method: 'POST' });
  },

  resetPassword(id: number): Promise<IssuedAccount> {
    return apiRequest<IssuedAccount>(`/admin/accounts/${id}/reset-password`, { method: 'POST' });
  },

  unlock(id: number): Promise<AccountResponse> {
    return apiRequest<AccountResponse>(`/admin/accounts/${id}/unlock`, { method: 'POST' });
  },
};
