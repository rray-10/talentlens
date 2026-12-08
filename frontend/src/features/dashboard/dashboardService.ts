// 首頁統計的資料來源：呼叫後端 /api/dashboard/*（見 backend/features/dashboard/router.py）。
// 所有數字由後端計算，前端不自行加總；頁面與元件只使用這裡回傳的型別。
import { apiDownload, apiRequest } from '../../api/client';
import type { DashboardCards, JobOption, Period, TrendWeek, WeeklyReport } from './types';

function jobParams(params: URLSearchParams, jobIds: number[]): void {
  jobIds.forEach((id) => params.append('job_ids', String(id)));
}

export function getJobs(): Promise<JobOption[]> {
  return apiRequest<JobOption[]>('/dashboard/jobs');
}

export function getCards(): Promise<DashboardCards> {
  return apiRequest<DashboardCards>('/dashboard/cards');
}

/** 近四週收件趨勢；jobIds 為空時為全部職缺總計 */
export function getTrend(jobIds: number[]): Promise<TrendWeek[]> {
  const params = new URLSearchParams();
  jobParams(params, jobIds);
  return apiRequest<TrendWeek[]>(`/dashboard/trend?${params.toString()}`);
}

/** 週報：畫面與 PDF 共用同一份後端資料 */
export function getReport(period: Period, jobIds: number[]): Promise<WeeklyReport> {
  const params = new URLSearchParams({ start: period.start, end: period.end });
  jobParams(params, jobIds);
  return apiRequest<WeeklyReport>(`/dashboard/report?${params.toString()}`);
}

/** 週報 PDF：呼叫後端 /dashboard/report.pdf */
export function downloadReportPdf(period: Period, jobIds: number[]): Promise<Blob> {
  const params = new URLSearchParams({ start: period.start, end: period.end });
  jobParams(params, jobIds);
  return apiDownload(`/dashboard/report.pdf?${params.toString()}`, 'application/pdf');
}
