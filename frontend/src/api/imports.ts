// 匯入信件 API（US-17）：手動選取 .eml 批次匯入
import { apiRequest } from './client';

/** 單一檔案的結果；outcome 為「新增」「已存在略過」「追問掛回」「無法讀取」 */
export interface ImportFileResult {
  file_name: string;
  outcome: string;
  /** 無法讀取時的原因，其餘為空字串 */
  detail: string;
}

export interface ImportResult {
  total: number;
  added: number;
  duplicate: number;
  followup: number;
  /** 非應徵信、尚未支援的格式、找不到原信的追問：未建立履歷，但有記錄或說明 */
  skipped: number;
  unreadable: number;
  results: ImportFileResult[];
}

/** 一次送出一批 .eml（最多 50 封，單檔 10 MB；前端已先檢查） */
export function importEmlFiles(files: File[]): Promise<ImportResult> {
  const formData = new FormData();
  for (const file of files) {
    formData.append('files', file, file.name);
  }
  return apiRequest<ImportResult>('/imports/eml', { method: 'POST', formData });
}

export interface SyncResult extends ImportResult {
  /** 還有新信超過單次上限未處理，可再同步一次 */
  has_more: boolean;
}

/**
 * 同步信件（P03）：從收信信箱抓最近幾天的新信並匯入。
 * 未設定信箱 400、同步進行中 409、信箱無法連線 502、用人主管 403，皆拋出 ApiError
 */
export function syncMailbox(): Promise<SyncResult> {
  return apiRequest<SyncResult>('/imports/sync', { method: 'POST' });
}
