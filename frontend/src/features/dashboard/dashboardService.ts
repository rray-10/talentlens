// 首頁統計的資料來源。
// 第一階段：使用假資料（與 auth/authConfig.ts 的 'mock' 模式相同做法）。
// 接後端時，只改這個檔案內部的實作；頁面與元件不需修改。
import { apiDownload } from '../../api/client';
import type { DashboardCards, JobOption, Period, TrendWeek, WeeklyReport } from './types';

const delay = <T,>(value: T): Promise<T> => new Promise((resolve) => setTimeout(() => resolve(value), 150));

const MOCK_JOBS: JobOption[] = [
  { id: 1, title: 'Java 後端工程師' },
  { id: 2, title: '前端工程師' },
  { id: 3, title: 'UI／UX 設計師' },
  { id: 4, title: '門市兼職人員' },
];

const MOCK_CARDS: DashboardCards = {
  pending: 24,
  today_new: 3,
  parse_failed: 2,
  waiting_result: 9,
};

// 每個職缺的每週收件數（週一起算，由舊到新，共四週）
const MOCK_TREND_BY_JOB: Record<number, number[]> = {
  1: [4, 6, 5, 3],
  2: [3, 2, 4, 2],
  3: [1, 2, 1, 1],
  4: [2, 3, 2, 1],
};

function weekStarts(todayMonday: string): Array<{ start: string; end: string }> {
  // 假資料：以傳入的「本週一」往回推四週
  const [y, m, d] = todayMonday.split('-').map(Number);
  const base = Date.UTC(y, m - 1, d);
  const day = 86_400_000;
  return [3, 2, 1, 0].map((back) => {
    const start = base - back * 7 * day;
    return {
      start: new Date(start).toISOString().slice(0, 10),
      end: new Date(start + 6 * day).toISOString().slice(0, 10),
    };
  });
}

export function getJobs(): Promise<JobOption[]> {
  return delay(MOCK_JOBS);
}

export function getCards(): Promise<DashboardCards> {
  return delay(MOCK_CARDS);
}

export function getTrend(jobIds: number[], todayMonday: string): Promise<TrendWeek[]> {
  const ids = jobIds.length > 0 ? jobIds : MOCK_JOBS.map((j) => j.id);
  const weeks = weekStarts(todayMonday);
  const trend = weeks.map((w, i) => ({
    ...w,
    count: ids.reduce((sum, id) => sum + (MOCK_TREND_BY_JOB[id]?.[i] ?? 0), 0),
    current: i === weeks.length - 1,
  }));
  return delay(trend);
}

/** 假資料週報：數字固定，只示範畫面；實際數字由後端依區間與職缺計算。 */
export function getReport(period: Period, jobIds: number[]): Promise<WeeklyReport> {
  const scale = jobIds.length > 0 ? jobIds.length / MOCK_JOBS.length : 1;
  const n = (value: number) => Math.max(0, Math.round(value * scale));
  const received = n(42);
  const forwarded = n(18);
  const interview = n(7);
  const hired = n(2);
  const rate = (a: number, b: number) => (b === 0 ? null : a / b);
  const byJob = (jobIds.length > 0 ? MOCK_JOBS.filter((j) => jobIds.includes(j.id)) : MOCK_JOBS).map((job, i) => {
    const r = 10 + i * 3;
    const f = Math.floor(r * 0.45);
    const iv = Math.floor(f * 0.4);
    const h = iv > 0 ? 1 : 0;
    return {
      job_id: job.id,
      title: job.title,
      received: r,
      forwarded: f,
      interview: iv,
      hired: h,
      rates: { forwarded: rate(f, r), interview: rate(iv, f), hired: rate(h, iv) },
    };
  });
  const prevReceived = n(37);
  const prevForwarded = n(14);
  const prevInterview = n(5);
  const prevHired = n(1);
  return delay({
    period,
    previous_period: { start: period.start, end: period.end },
    archive_reasons: [
      { label: '已錄取', count: 3 },
      { label: '已婉拒', count: 4 },
      { label: '不符資格', count: 5 },
      { label: '其他', count: 3 },
    ],
    status_counts: [
      { label: '待篩選', count: n(24) },
      { label: '已轉寄主管', count: n(9) },
      { label: '面試中', count: interview },
      { label: '已錄取', count: hired },
      { label: '未錄取', count: n(6) },
    ],
    funnel: {
      total: {
        received,
        forwarded,
        interview,
        hired,
        rates: { forwarded: rate(forwarded, received), interview: rate(interview, forwarded), hired: rate(hired, interview) },
      },
      by_job: byJob,
    },
    previous_funnel: {
      total: {
        received: prevReceived,
        forwarded: prevForwarded,
        interview: prevInterview,
        hired: prevHired,
        rates: { forwarded: rate(prevForwarded, prevReceived), interview: rate(prevInterview, prevForwarded), hired: rate(prevHired, prevInterview) },
      },
    },
    generated_at: '2026-12-08 12:00',
  });
}

/** 週報 PDF：呼叫後端 /dashboard/report.pdf（需登入；登入 API 完成前會回 401）。 */
export function downloadReportPdf(period: Period, jobIds: number[]): Promise<Blob> {
  const params = new URLSearchParams({ start: period.start, end: period.end });
  jobIds.forEach((id) => params.append('job_ids', String(id)));
  return apiDownload(`/dashboard/report.pdf?${params.toString()}`, 'application/pdf');
}
