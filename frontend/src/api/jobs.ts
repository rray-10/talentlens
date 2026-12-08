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
  team_id: number | null;
  team: string | null;
  recruiter_id: number;
  recruiter: string;
  hiring_manager_id: number;
  hiring_manager: string;
  is_open: boolean;
  alias_count: number;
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
  team_id: number | null;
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
