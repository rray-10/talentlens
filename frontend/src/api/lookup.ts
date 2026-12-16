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

export interface LookupJob {
  id: number;
  title: string;
  is_open: boolean;
}

export const lookupApi = {
  departments(): Promise<{ items: Department[] }> {
    return apiRequest<{ items: Department[] }>('/lookup/departments');
  },


  recruiters(): Promise<{ items: Recruiter[] }> {
    return apiRequest<{ items: Recruiter[] }>('/lookup/recruiters');
  },

  /** 職缺選項（含是否開放中），招募專員與管理員可讀 */
  jobs(): Promise<{ items: LookupJob[] }> {
    return apiRequest<{ items: LookupJob[] }>('/lookup/jobs');
  },

};
