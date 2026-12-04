// 共用常數與型別（只寫常數，不寫業務邏輯）

/** 履歷狀態（「封存」為獨立旗標 is_archived，不在此列） */
export const RESUME_STATUS = ['待篩選', '已轉寄主管', '面試中', '已錄取', '未錄取'] as const;
export type ResumeStatus = (typeof RESUME_STATUS)[number];

/** 每個狀態對應的 Ant Design Tag 顏色，給 StatusTag 使用 */
export const RESUME_STATUS_COLOR: Record<ResumeStatus, string> = {
  待篩選: 'default',
  已轉寄主管: 'processing',
  面試中: 'warning',
  已錄取: 'success',
  未錄取: 'error',
};

/** 封存原因 */
export const ARCHIVE_REASONS = [
  '不符資格',
  '已錄取',
  '已婉拒',
  '重複投遞',
  '非應徵信',
  '其他',
] as const;
export type ArchiveReason = (typeof ARCHIVE_REASONS)[number];

/** 應徵來源管道 */
export const SOURCE_CHANNELS = [
  'A 人力銀行',
  'B 人力銀行',
  'C 打工平台',
  'D 人才網',
  '內推',
  '自行投遞',
] as const;
export type SourceChannel = (typeof SOURCE_CHANNELS)[number];
