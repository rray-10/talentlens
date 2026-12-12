// 開發用：解析紀錄 API（只在後端設定 TL_DEV_PARSE_LOG=1 時存在）。上線前移除，見 README。
import { apiRequest } from './client';

export interface ParseRunItem {
  id: number;
  created_at: string;
  resume_id: number | null;
  parser: string | null;
  ai_provider: string | null;
  ai_model: string | null;
  duration_ms: number;
  outcome: string;
  fields_filled: number | null;
  error: string | null;
}

export function fetchParseRuns(): Promise<{ items: ParseRunItem[] }> {
  return apiRequest<{ items: ParseRunItem[] }>('/dev/parse-runs');
}
