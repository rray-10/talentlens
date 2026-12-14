// 履歷 API 的請求函式與型別（P03 履歷列表、P04 履歷詳情）
import type { ArchiveReason, ResumeStatus, SourceChannel } from '../lib/constants';

export interface StageEntry {
  stage: ResumeStage;
  entered_at: string | null;
  source: '手動' | '批次' | '系統' | null;
}

/** 配對結果（與資料庫 CHECK 一致） */
export type MatchResult = '待確認' | '符合' | '不符合';
/** 流程階段（只有符合者有階段；錄取、未錄取會結案） */
export type ResumeStage = '待聯繫' | '已聯繫' | '已安排面試' | '錄取' | '未錄取';
export type ResumeOrigin = '應徵' | '轉介';
export const MATCH_RESULT_OPTIONS = ['待確認', '符合', '不符合'] as const;
export const RESUME_STAGE_OPTIONS = ['待聯繫', '已聯繫', '已安排面試', '錄取', '未錄取'] as const;
import { apiDownload, apiRequest } from './client';

/** 列表一列。解析不到的欄位為 null（畫面顯示「未解析」） */
export interface ResumeListItem {
  id: number;
  /** 條件摘要：缺的必要條件、待判定的條件，或「必要條件皆通過」；沒有條件時為空字串 */
  condition_summary: string;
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
  origin: ResumeOrigin;
  match_result: MatchResult;
  stage: ResumeStage | null;
  closed_at: string | null;
  close_reason: string | null;
  /** 負責 HR；未分類為 null（畫面顯示「—」） */
  recruiter: string | null;
  parse_failed: boolean;
  needs_manual_fill: boolean;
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
  'result',
  'recruiter',
] as const;
export type ResumeSortField = (typeof RESUME_SORT_FIELDS)[number];

/** 列表查詢條件；與網址 query string 同名（見 features/resumes/listQuery.ts） */
export interface ResumeListParams {
  q?: string;
  /** 職缺 id，或 'unclassified' */
  job?: string;
  source?: SourceChannel;
  /** 可轉介（不符合且未結案）用 referrable */
  match_result?: MatchResult | 'referrable';
  stage?: ResumeStage;
  /** open：未結案（預設）；all：包含已結案 */
  closed?: 'open' | 'all';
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

/**
 * P03 匯出 Excel：依目前篩選、搜尋與排序匯出全部符合的履歷（不分頁，忽略 page）。
 * 用人主管 403；筆數超過上限 400（EXPORT_TOO_LARGE），皆拋出 ApiError
 */
export function downloadResumeExcel(params: ResumeListParams): Promise<Blob> {
  const query = toSearchParams({ ...params, page: undefined }).toString();
  return apiDownload(`/resumes/export.xlsx${query === '' ? '' : `?${query}`}`, 'spreadsheetml');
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
  match_result: MatchResult;
  stage: ResumeStage | null;
  origin: ResumeOrigin;
  referred_from_id: number | null;
  closed_at: string | null;
  close_reason: string | null;
  completeness: '完整' | '部分' | null;
  parse_failed: boolean;
  needs_manual_fill: boolean;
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
  /** 所屬信件（投遞或追問），用來對應到投遞列 */
  email_id: number;
  file_name: string;
  mime_type: string | null;
  file_size: number | null;
}

export interface StatusHistoryEntry {
  event: '建立' | '流程變更' | '配對判定' | '人工審核' | '結案' | '還原' | '指派' | '聯繫求職者' | '轉介';
  source: '手動' | '批次' | '系統';
  /** null = 系統 */
  operator: string | null;
  old_value: string | null;
  new_value: string | null;
  note: string | null;
  changed_at: string;
}

/** 條件判定（含引用的履歷段落） */
export interface MatchResultItem {
  /** 條件 id，審核時使用；null 代表沒有對應的條件 */
  condition_id: number | null;
  type: '必要' | '加分';
  kind: string;
  condition: string;
  verdict: '符合' | '不符合' | '待確認';
  reason: string;
  evidence: string | null;
  is_manual: boolean;
  reviewed_at: string | null;
}

export interface ReminderItem {
  kind: '通勤' | '到職日' | '期望薪資' | '薪資單位不同' | '年資不一致';
  detail: string;
  evidence: string | null;
}

export interface DeliveryItem {
  id: number;
  email_id: number;
  platform: SourceChannel;
  applied_at: string | null;
  received_at: string;
  is_latest: boolean;
}

export interface ReferralContact {
  channel: '電話' | 'Email' | '其他';
  contacted_at: string;
  result: '求職者同意' | '求職者婉拒' | '未回覆';
  note: string | null;
  contacted_by: string;
}

export interface ReferralItem {
  id: number;
  target_job: string;
  status: '未回覆' | '求職者婉拒' | '求職者同意';
  converted_resume_id: number | null;
  converted_at: string | null;
  /** 只有人資看得到聯繫紀錄 */
  contacts: ReferralContact[];
}

export interface ReferredFrom {
  id: number;
  accessible: boolean;
  job_title: string | null;
  match_result: MatchResult | null;
  close_reason: string | null;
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
  /** 轉介來的履歷：原履歷；無權查看時 accessible 為 false，不給連結 */
  referred_from: ReferredFrom | null;
  work_experiences: WorkExperience[];
  skills: string[];
  languages: LanguageSkill[];
  match_results: MatchResultItem[];
  reminders: ReminderItem[];
  /** 投遞版本，依投遞時間新到舊；is_latest 為最終版 */
  deliveries: DeliveryItem[];
  /** 第一封為原始應徵信，其後為追問信 */
  emails: ResumeEmail[];
  attachments: ResumeAttachment[];
  status_history: StatusHistoryEntry[];
  referrals: ReferralItem[];
  /** 用人主管為 null（備註整塊不顯示） */
  notes: ResumeNote[] | null;
  can_edit: boolean;
  closed: boolean;
  /** 目前可以改成的流程階段（結案、不符合、待確認時為空） */
  allowed_stages: ResumeStage[];
  /** 每個階段最近一次進入的時間與來源（沒有進入過的為 null） */
  stage_timeline: StageEntry[];
  can_close: boolean;
  can_restore: boolean;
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

/** 流程、結案、還原、人工審核共用的回傳（變更後的配對結果與流程） */
export interface FlowResult {
  id: number;
  match_result: MatchResult;
  stage: ResumeStage | null;
  closed: boolean;
  close_reason: string | null;
}

export const MANUAL_CLOSE_REASONS = ['不符資格', '未回覆', '求職者婉拒', '非應徵信', '其他'] as const;
export type ManualCloseReason = (typeof MANUAL_CLOSE_REASONS)[number];

/** 變更流程階段。往回移動需要 note；錄取、未錄取會同時結案 */
export function changeResumeStage(id: number, stage: ResumeStage, note: string | null): Promise<FlowResult> {
  return apiRequest(`/resumes/${id}/stage`, { method: 'POST', body: { stage, note } });
}

/** 結案（獨立旗標，不改配對結果與流程階段） */
export function closeResume(id: number, reason: ManualCloseReason, note: string | null): Promise<FlowResult> {
  return apiRequest(`/resumes/${id}/close`, { method: 'POST', body: { reason, note } });
}

/** 還原：回到結案前的配對結果與流程階段 */
export function restoreResumeFlow(id: number): Promise<FlowResult> {
  return apiRequest(`/resumes/${id}/restore`, { method: 'POST' });
}

/** 人工審核：待確認 → 符合（進入待聯繫）或不符合。理由必填 */
export function reviewResumeMatch(id: number, verdict: '符合' | '不符合', reason: string): Promise<FlowResult> {
  return apiRequest(`/resumes/${id}/match-review`, { method: 'POST', body: { verdict, reason } });
}

/** 逐條件人工審核：待確認的條件改為符合或不符合，理由必填 */
export function reviewResumeCondition(
  resumeId: number,
  conditionId: number,
  verdict: '符合' | '不符合',
  reason: string,
): Promise<{ resume_id: number; condition_id: number; verdict: string; match_result: MatchResult; stage: ResumeStage | null; pending_conditions: number }> {
  return apiRequest(`/resumes/${resumeId}/match-results/${conditionId}/review`, {
    method: 'POST',
    body: { verdict, reason },
  });
}
