// 下拉選單與收件人清單（對應 backend/features/accounts/lookup.py）
import { apiRequest } from './client';

export interface Department {
  id: number;
  name: string;
}

export interface Recruiter {
  id: number;
  name: string;
}

export const lookupApi = {
  departments(): Promise<{ items: Department[] }> {
    return apiRequest<{ items: Department[] }>('/lookup/departments');
  },


  recruiters(): Promise<{ items: Recruiter[] }> {
    return apiRequest<{ items: Recruiter[] }>('/lookup/recruiters');
  },

};
