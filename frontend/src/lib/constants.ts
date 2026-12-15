// 共用常數與型別（只寫常數，不寫業務邏輯）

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
export const SOURCE_CHANNELS = ['104', '111', '小雞上工', '內推', '自行投遞', '其他（待確認）'] as const;
export type SourceChannel = (typeof SOURCE_CHANNELS)[number];
