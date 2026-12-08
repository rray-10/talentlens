// 下拉選單與收件人清單（對應 backend/features/accounts/lookup.py）
import { apiRequest } from './client';

export interface Department {
  id: number;
  name: string;
}

export interface Team {
  id: number;
  name: string;
  department_id: number;
  department: string;
}

export interface Recruiter {
  id: number;
  name: string;
}

/** 啟用中的用人主管；給轉寄收件人勾選清單用（阿圭）。停用的主管不會出現。 */
export interface ManagerOption {
  id: number;
  name: string;
  department: string | null;
}

export const lookupApi = {
  departments(): Promise<{ items: Department[] }> {
    return apiRequest<{ items: Department[] }>('/lookup/departments');
  },

  teams(): Promise<{ items: Team[] }> {
    return apiRequest<{ items: Team[] }>('/lookup/teams');
  },

  recruiters(): Promise<{ items: Recruiter[] }> {
    return apiRequest<{ items: Recruiter[] }>('/lookup/recruiters');
  },

  managers(): Promise<{ items: ManagerOption[] }> {
    return apiRequest<{ items: ManagerOption[] }>('/lookup/managers');
  },
};
