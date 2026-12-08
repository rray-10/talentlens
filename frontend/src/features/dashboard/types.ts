// 首頁統計的資料型別。欄位名稱與後端 backend/features/dashboard/service.py 的輸出一致。

export interface DashboardCards {
  pending: number;
  today_new: number;
  parse_failed: number;
  waiting_result: number;
}

export interface TrendWeek {
  start: string; // YYYY-MM-DD（台北時間）
  end: string;
  count: number;
  current: boolean; // 是否為本週（尚未結束）
}

export interface Period {
  start: string; // YYYY-MM-DD，含
  end: string; // YYYY-MM-DD，含
}

export interface SummaryCounts {
  received: number;
  parse_failed: number;
  forwarded: number;
  archived: number;
}

export interface LabelCount {
  label: string;
  count: number;
}

/** 轉換率；分母為 0 時為 null，畫面顯示「—」 */
export interface StageRates {
  forwarded: number | null;
  interview: number | null;
  hired: number | null;
}

export interface FunnelCounts {
  received: number;
  forwarded: number;
  interview: number;
  hired: number;
}

export interface FunnelRow extends FunnelCounts {
  job_id: number | null;
  title: string;
  rates: StageRates;
}

export interface FunnelTotal extends FunnelCounts {
  rates: StageRates;
}

export interface WeeklyReport {
  period: Period;
  previous_period: Period;
  summary: SummaryCounts;
  previous_summary: SummaryCounts;
  archive_reasons: LabelCount[];
  status_counts: LabelCount[];
  funnel: {
    total: FunnelTotal;
    by_job: FunnelRow[];
  };
}

export interface JobOption {
  id: number;
  title: string;
}
