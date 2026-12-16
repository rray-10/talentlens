// 首頁統計的資料型別。欄位名稱與後端 backend/features/dashboard/service.py 的輸出一致。

export interface DashboardCards {
  today_new: number;
  matched_contact: number;
  pending_referral: number;
  parse_failed: number;
}

export interface TrendWeek {
  start: string; // YYYY-MM-DD（台北時間）
  end: string;
  count: number | null; // null = 尚未到達的期間（留空）
  current: boolean; // 是否包含今天（尚未結束）
}

export interface Period {
  start: string; // YYYY-MM-DD，含
  end: string; // YYYY-MM-DD，含
}

export interface DateRange {
  start: string; // YYYY-MM-DD，含
  end: string; // YYYY-MM-DD，含
}

export type CompareMode = 'off' | 'lastYear' | 'custom';

export interface LabelCount {
  label: string;
  count: number;
}

/** 轉換率；分母為 0 時為 null，畫面顯示「—」 */
export interface StageRates {
  matched: number | null; // 符合 ÷ 收到
  interview: number | null; // 已安排面試 ÷ 符合
  hired: number | null; // 已錄取 ÷ 已安排面試
}

export interface FunnelCounts {
  received: number;
  matched: number;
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

export interface SourceRow extends FunnelCounts {
  source: string;
  rates: StageRates;
}

export interface SourceReport {
  total: FunnelTotal;
  by_source: SourceRow[];
}

export interface CloseReason {
  key: string; // 資料值，例如 已錄取
  label: string; // 畫面名稱，例如 錄取
  count: number;
}

export interface CrossCell extends FunnelCounts {
  job_id: number | null;
  title: string;
  source: string;
  rates: StageRates;
}

export interface WeekSummary {
  received: number;
  parse_failed: number;
  matched: number;
  closed: number;
}

export interface WeeklyReport {
  period: Period;
  compare_mode: CompareMode;
  /** 對比期間關閉時為 null */
  previous_period: Period | null;
  summary: WeekSummary;
  previous_summary: WeekSummary | null;
  close_reasons: CloseReason[];
  status_counts: LabelCount[];
  funnel: {
    total: FunnelTotal;
    by_job: FunnelRow[];
  };
  previous_funnel: { total: FunnelTotal } | null;
  sources: SourceReport;
  cross: { cells: CrossCell[] };
  /** 資料時間（台北時間 YYYY-MM-DD HH:MM）；各狀態人數為此時的目前狀態 */
  generated_at: string;
}

export interface JobOption {
  id: number;
  title: string;
}
