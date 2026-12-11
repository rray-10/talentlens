// 自動收信 API：手動「立即抓信」（每日排程由後端自行執行）
import { apiRequest } from './client';

/** 沒處理完的一封信 */
export interface FetchProblem {
  /** 收件資料夾中的檔名；重試已達上限時為 failed/ 底下的檔名 */
  file_name: string;
  outcome: string;
  /** 給 HR 看的原因與處理方式 */
  reason: string;
  /** 信件主旨；檔案讀不出來時為 null */
  subject: string | null;
}

export interface FetchMailboxResult {
  /** 這次處理的信件封數（含留在收件資料夾的） */
  total: number;
  /** 新增履歷（不含重複投遞） */
  added: number;
  /** 重複投遞：有建立履歷，並標記為既有履歷的重複 */
  duplicate_submission: number;
  /** 之前已處理過的信，這次略過、不建立履歷 */
  skipped: number;
  followup: number;
  not_application: number;
  /** 處理失敗、格式未支援、追問找不到原履歷、讀不出來：留在收件資料夾，下次再試 */
  kept: number;
  /** 處理失敗已達重試上限：已移到收件資料夾的 failed/，需 HR 手動處理 */
  gave_up: number;
  /** 之前 AI 解析失敗、這次補解析成功的履歷數 */
  reparsed: number;
  /** 各結果分類的封數，key 為後端的結果名稱 */
  outcomes: Record<string, number>;
  /** 沒處理完的信（kept 與 gave_up），逐封列出 */
  problems: FetchProblem[];
}

/** 最近一次抓信（手動或排程）的狀態；只存在後端記憶體，後端重開後清空 */
export interface FetchStatus {
  running: boolean;
  /** 「手動」或「排程」；後端啟動後尚未抓過信時為 null */
  trigger: string | null;
  /** 台北時間字串 'YYYY-MM-DD HH:MM:SS' */
  started_at: string | null;
  finished_at: string | null;
  /** 抓信過程發生錯誤（細節只在伺服器紀錄） */
  failed: boolean;
  /** 成功完成後才有值 */
  result: FetchMailboxResult | null;
}

/** 開始抓信（後端在背景執行，立即回 202）；正在抓信時回 409 FETCH_RUNNING */
export function startFetchMailbox(): Promise<FetchStatus> {
  return apiRequest<FetchStatus>('/imports/fetch', { method: 'POST' });
}

export function getFetchStatus(): Promise<FetchStatus> {
  return apiRequest<FetchStatus>('/imports/fetch/status');
}
