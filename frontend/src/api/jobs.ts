// 職缺與負責人 API（P07，只有系統管理員）。對應 backend/features/jobs/router.py
import { apiRequest } from './client';

export const SOURCE_OPTIONS = [
  'A 人力銀行',
  'B 人力銀行',
  'C 打工平台',
  'D 人才網',
  '內推',
  '自行投遞',
] as const;
export type JobSource = (typeof SOURCE_OPTIONS)[number];

export interface JobListItem {
  id: number;
  title: string;
  department_id: number;
  department: string;
  recruiter_id: number;
  recruiter: string;
  hiring_manager_id: number;
  hiring_manager: string;
  is_open: boolean;
  alias_count: number;
  /** 正職、兼職、實習 */
  employment_type: '正職' | '兼職' | '實習' | null;
  headcount: number | null;
  opened_at: string | null;
  work_location: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_unit: '月' | '時' | null;
  required_count: number;
  preferred_count: number;
}

export interface JobConditionItem {
  type: '必要' | '加分';
  kind: string;
  value: string;
  raw_text: string;
  source_row: number;
  file_name: string;
}

export interface JobAlias {
  id: number;
  source: JobSource;
  platform_title: string;
}

export interface JobDetail extends JobListItem {
  aliases: JobAlias[];
}

export interface JobInput {
  title: string;
  department_id: number | null;
  recruiter_id: number | null;
  hiring_manager_id: number | null;
  aliases: { source: JobSource; platform_title: string }[];
}

export interface JobSaveResult {
  job: JobDetail & { rematched?: number };
}

export const jobsApi = {
  list(): Promise<{ items: JobListItem[] }> {
    return apiRequest<{ items: JobListItem[] }>('/admin/jobs');
  },

  conditions(id: number): Promise<{ required: JobConditionItem[]; preferred: JobConditionItem[] }> {
    return apiRequest(`/admin/jobs/${id}/conditions`);
  },

  get(id: number): Promise<{ job: JobDetail }> {
    return apiRequest<{ job: JobDetail }>(`/admin/jobs/${id}`);
  },

  create(input: JobInput): Promise<JobSaveResult> {
    return apiRequest<JobSaveResult>('/admin/jobs', { method: 'POST', body: input });
  },

  update(id: number, input: JobInput): Promise<JobSaveResult> {
    return apiRequest<JobSaveResult>(`/admin/jobs/${id}`, { method: 'PATCH', body: input });
  },

  close(id: number): Promise<{ job: JobDetail }> {
    return apiRequest<{ job: JobDetail }>(`/admin/jobs/${id}/close`, { method: 'POST' });
  },

  open(id: number): Promise<{ job: JobDetail }> {
    return apiRequest<{ job: JobDetail }>(`/admin/jobs/${id}/open`, { method: 'POST' });
  },
};
