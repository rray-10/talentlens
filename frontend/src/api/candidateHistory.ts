// 歷史紀錄（設定 → 歷史紀錄）：Excel 匯入與目前的摘要，僅系統管理員
import { apiRequest } from './client';

export interface HistoryImportRow {
  row: number;
  data: {
    email: string | null;
    phone: string | null;
    name: string | null;
    kind: '應徵' | '任職' | null;
    start_on: string | null;
    end_on: string | null;
    job_title: string | null;
    interview_on: string | null;
    outcome: string | null;
    blacklisted: 0 | 1;
    note: string | null;
  };
  /** 新增、更新、不變、錯誤 */
  action: '新增' | '更新' | '不變' | '錯誤';
  /** 更新時有變動的欄位名稱 */
  changes: string[];
  error: string | null;
  warning: string | null;
}

export interface HistoryImportResult {
  dry_run: boolean;
  imported: boolean;
  added?: number;
  updated?: number;
  rows: HistoryImportRow[];
  summary: {
    rows: number;
    errors: number;
    added: number;
    updated: number;
    unchanged: number;
    match_keys: number;
    blacklisted_keys: number;
    warnings: number;
  };
}

export interface HistorySummary {
  rows: number;
  imported_at: string | null;
}

export function fetchHistorySummary(): Promise<HistorySummary> {
  return apiRequest<HistorySummary>('/admin/candidate-history');
}

export function previewHistoryImport(form: FormData): Promise<HistoryImportResult> {
  return apiRequest<HistoryImportResult>('/admin/candidate-history/import?dry_run=true', { method: 'POST', formData: form });
}

export function runHistoryImport(form: FormData): Promise<HistoryImportResult> {
  return apiRequest<HistoryImportResult>('/admin/candidate-history/import?dry_run=false', { method: 'POST', formData: form });
}
