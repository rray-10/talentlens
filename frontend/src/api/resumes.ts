// 履歷 API 的請求函式與型別（P03 履歷列表、P04 履歷詳情）
import type { ResumeStatus, SourceChannel } from '../lib/constants';
import { apiRequest } from './client';

/** 列表一列。解析不到的欄位為 null（畫面顯示「未解析」） */
export interface ResumeListItem {
  id: number;
  /** ISO 8601，帶 +08:00 */
  received_at: string;
  name: string | null;
  /** null = 未分類 */
  job_id: number | null;
  /** 未分類時為「未分類」 */
  job_title: string;
  source: SourceChannel | null;
  school: string | null;
  major: string | null;
  degree: string | null;
  /** 顯示用，如「3~4年」 */
  experience_range: string | null;
  status: ResumeStatus;
  /** 負責 HR；未分類為 null（畫面顯示「—」） */
  recruiter: string | null;
  parse_failed: boolean;
  needs_manual_fill: boolean;
  /** 重複投遞時為前一筆履歷 id */
  duplicate_of: number | null;
  is_read: boolean;
}

export interface ResumeListResponse {
  items: ResumeListItem[];
  total: number;
  /** 實際回傳的頁碼；網址頁碼超出範圍時後端會改成最後一頁 */
  page: number;
  page_size: number;
}

export const RESUME_SORT_FIELDS = [
  'received_at',
  'name',
  'job',
  'source',
  'education',
  'experience',
  'status',
  'recruiter',
] as const;
export type ResumeSortField = (typeof RESUME_SORT_FIELDS)[number];

/** 列表查詢條件；與網址 query string 同名（見 features/resumes/listQuery.ts） */
export interface ResumeListParams {
  q?: string;
  /** 職缺 id，或 'unclassified' */
  job?: string;
  source?: SourceChannel;
  status?: ResumeStatus;
  /** YYYY-MM-DD */
  received_from?: string;
  /** YYYY-MM-DD，含當天 */
  received_to?: string;
  exp_min?: number;
  exp_max?: number;
  parse_failed?: boolean;
  sort?: ResumeSortField;
  order?: 'asc' | 'desc';
  page?: number;
}

export function toSearchParams(params: ResumeListParams): URLSearchParams {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === '' || value === false) {
      continue;
    }
    search.set(key, String(value));
  }
  return search;
}

export interface StatusChangeResponse {
  id: number;
  status: ResumeStatus;
  /** 變更後手動可選的下一個狀態 */
  next_statuses: ResumeStatus[];
}

/** HR 手動變更狀態（P04）。不合法 400、已封存 409、無權限 403，皆拋出 ApiError */
export function changeResumeStatus(id: number, status: ResumeStatus): Promise<StatusChangeResponse> {
  return apiRequest<StatusChangeResponse>(`/resumes/${id}/status`, {
    method: 'PATCH',
    body: { status },
  });
}

export interface BatchStatusResponse {
  succeeded: number[];
  failed: { id: number; code: string; message: string }[];
}

/** 批次變更狀態（P03）。部分失敗不拋錯，失敗的筆數與原因在 failed */
export function batchChangeResumeStatus(
  ids: number[],
  status: ResumeStatus,
): Promise<BatchStatusResponse> {
  return apiRequest<BatchStatusResponse>('/resumes/batch-status', {
    method: 'POST',
    body: { ids, status },
  });
}

/** 篩選列「應徵職缺」的選項；id 為 null 代表「未分類」（只有 admin 會有） */
export interface JobOption {
  id: number | null;
  title: string;
}

export function fetchJobOptions(): Promise<{ items: JobOption[] }> {
  return apiRequest<{ items: JobOption[] }>('/resumes/job-options');
}

export function fetchResumeList(params: ResumeListParams): Promise<ResumeListResponse> {
  const query = toSearchParams(params).toString();
  return apiRequest<ResumeListResponse>(`/resumes${query === '' ? '' : `?${query}`}`);
}
