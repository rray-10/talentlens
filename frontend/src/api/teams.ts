// 組別管理 API（僅系統管理員）。對應 backend/features/org/router.py
import { apiRequest } from './client';

export interface TeamItem {
  id: number;
  name: string;
  department_id: number;
  department: string;
  is_active: boolean;
  job_count: number;
  member_count: number;
}

export interface TeamInput {
  name: string;
  department_id: number | null;
}

export const teamsApi = {
  list(): Promise<{ items: TeamItem[] }> {
    return apiRequest<{ items: TeamItem[] }>('/admin/teams');
  },
  create(input: TeamInput): Promise<{ team: TeamItem }> {
    return apiRequest<{ team: TeamItem }>('/admin/teams', { method: 'POST', body: input });
  },
  update(id: number, input: Partial<TeamInput>): Promise<{ team: TeamItem }> {
    return apiRequest<{ team: TeamItem }>(`/admin/teams/${id}`, { method: 'PATCH', body: input });
  },
  disable(id: number): Promise<{ team: TeamItem }> {
    return apiRequest<{ team: TeamItem }>(`/admin/teams/${id}/disable`, { method: 'POST' });
  },
  enable(id: number): Promise<{ team: TeamItem }> {
    return apiRequest<{ team: TeamItem }>(`/admin/teams/${id}/enable`, { method: 'POST' });
  },
};
