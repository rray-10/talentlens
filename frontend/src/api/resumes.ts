// 履歷 API 的請求函式與型別（P03 履歷列表、P04 履歷詳情）
import type { ArchiveReason, ResumeStatus, SourceChannel } from '../lib/constants';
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
  /** 只有 P05 已封存列表才有（ISO 8601）；P03 不回傳 */
  archived_at?: string | null;
  /** 只有 P05 已封存列表才有；P03 不回傳 */
  archive_reason?: string | null;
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

/** 封存（P04）。原因必填；已封存 409、無權限 403，皆拋出 ApiError */
export function archiveResume(id: number, reason: ArchiveReason): Promise<{ id: number; archived: boolean }> {
  return apiRequest(`/resumes/${id}/archive`, { method: 'POST', body: { reason } });
}

/** 還原（P04、P05）。狀態回到封存前；未封存 409 */
export function restoreResume(id: number): Promise<{ id: number; archived: boolean }> {
  return apiRequest(`/resumes/${id}/restore`, { method: 'POST' });
}

/** 批次封存（P03）。部分失敗不拋錯，失敗的筆數與原因在 failed */
export function batchArchiveResumes(ids: number[], reason: ArchiveReason): Promise<BatchStatusResponse> {
  return apiRequest<BatchStatusResponse>('/resumes/batch-archive', {
    method: 'POST',
    body: { ids, reason },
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

/** P05 已封存列表；條件與 P03 相同。用人主管 403 */
export function fetchArchivedResumeList(params: ResumeListParams): Promise<ResumeListResponse> {
  const query = toSearchParams(params).toString();
  return apiRequest(`/resumes/archived${query === '' ? '' : `?${query}`}`);
}

/** 永久刪除（P05，僅系統管理員）。未封存 409；成功後 files_failed 為檔案刪除失敗筆數 */
export function permanentDeleteResume(id: number): Promise<{ id: number; deleted: boolean; files_failed: number }> {
  return apiRequest(`/resumes/${id}/permanent-delete`, { method: 'POST' });
}

// ---------- P04 履歷詳情 ----------

/** 解析欄位：null 代表未解析（畫面顯示「未解析」） */
export interface ResumeDetailFields {
  id: number;
  job_id: number | null;
  job_title: string;
  recruiter: string | null;
  status: ResumeStatus;
  completeness: '完整' | '部分' | null;
  parse_failed: boolean;
  needs_manual_fill: boolean;
  duplicate_of: number | null;
  received_at: string;
  source: SourceChannel | null;
  platform_title: string | null;
  applied_at: string | null;
  platform_code: string | null;
  referrer: string | null;
  name: string | null;
  english_name: string | null;
  email: string | null;
  phone: string | null;
  residence: string | null;
  nationality: string | null;
  employment_status: string | null;
  work_type: string | null;
  expected_salary: string | null;
  available_date: string | null;
  desired_location: string | null;
  available_shifts: string | null;
  contact_time: string | null;
  school: string | null;
  major: string | null;
  degree: string | null;
  graduation_year: number | null;
  other_education: string | null;
  experience_range: string | null;
  certificates: string | null;
  driving_license: string | null;
  links: string | null;
  cover_letter: string | null;
  autobiography: string | null;
  archived_at: string | null;
  archive_reason: string | null;
}

export interface WorkExperience {
  company: string | null;
  title: string | null;
  /** YYYY-MM */
  start_month: string | null;
  end_month: string | null;
  is_current: boolean;
  industry: string | null;
  company_size: string | null;
  description: string | null;
}

export interface LanguageSkill {
  language: string;
  listening: string | null;
  speaking: string | null;
  reading: string | null;
  writing: string | null;
}

export interface ResumeEmail {
  id: number;
  kind: '應徵' | '追問';
  subject: string | null;
  sender: string;
  received_at: string;
  /** 一律為純文字（HTML 信件已在後端轉成文字） */
  body: string;
  is_read: boolean;
}

export interface ResumeAttachment {
  id: number;
  file_name: string;
  mime_type: string | null;
  file_size: number | null;
}

export interface StatusHistoryEntry {
  event: '建立' | '狀態變更' | '封存' | '還原';
  /** null = 系統 */
  operator: string | null;
  old_status: ResumeStatus | null;
  new_status: ResumeStatus;
  /** 封存、還原時為封存原因 */
  note: string | null;
  changed_at: string;
}

export interface ForwardEntry {
  sent_at: string;
  recipient: string;
  result: '成功' | '失敗';
  error_message: string | null;
  sender: string;
}

export interface ResumeNote {
  id: number;
  content: string;
  author: string;
  created_at: string;
}

export interface ResumeDetail {
  resume: ResumeDetailFields;
  /** 重複投遞的前一筆，目前使用者是否有權查看（沒有權限時只顯示文字，不給連結） */
  duplicate_accessible: boolean;
  work_experiences: WorkExperience[];
  skills: string[];
  languages: LanguageSkill[];
  /** 第一封為原始應徵信，其後為追問信 */
  emails: ResumeEmail[];
  attachments: ResumeAttachment[];
  status_history: StatusHistoryEntry[];
  forwards: ForwardEntry[];
  /** 用人主管為 null（備註整塊不顯示） */
  notes: ResumeNote[] | null;
  can_edit: boolean;
  /** 手動可選的下一個狀態；已封存、結案或無權限時為空陣列 */
  next_statuses: ResumeStatus[];
}

/** 詳情（同時標為已讀）。無權 403、不存在 404，皆拋出 ApiError */
export function fetchResumeDetail(id: number): Promise<ResumeDetail> {
  return apiRequest<ResumeDetail>(`/resumes/${id}`);
}

/** 上一份／下一份：直接帶入列表頁的 query string（含 ?），後端依同一組條件排序 */
export function fetchResumeNeighbors(
  id: number,
  search: string,
): Promise<{ prev_id: number | null; next_id: number | null }> {
  return apiRequest(`/resumes/${id}/neighbors${search}`);
}

/** 切到「原始信件」分頁時呼叫 */
export function markResumeEmailsRead(id: number): Promise<void> {
  return apiRequest<void>(`/resumes/${id}/emails/read`, { method: 'POST' });
}

export function addResumeNote(id: number, content: string): Promise<ResumeNote> {
  return apiRequest<ResumeNote>(`/resumes/${id}/notes`, { method: 'POST', body: { content } });
}

/** 附件網址（需登入的下載 API，不是公開網址）；PDF 預設 inline 供 iframe 預覽 */
export function attachmentUrl(resumeId: number, attachmentId: number, download = false): string {
  return `/api/resumes/${resumeId}/attachments/${attachmentId}${download ? '?download=true' : ''}`;
}
