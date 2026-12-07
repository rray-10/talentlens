// 履歷狀態流程（與後端 backend/features/resumes/status.py 一致；後端仍會再驗證一次）
import type { ResumeStatus } from '../../lib/constants';

/** 「已轉寄主管」只能經轉寄產生，不出現在手動選單 */
export const FORWARDED_STATUS: ResumeStatus = '已轉寄主管';

const NEXT_STATUSES: Record<ResumeStatus, readonly ResumeStatus[]> = {
  待篩選: ['已轉寄主管', '未錄取'],
  已轉寄主管: ['面試中', '未錄取'],
  面試中: ['已錄取', '未錄取'],
  已錄取: [],
  未錄取: [],
};

/** HR 手動可選的下一個狀態（P04 下拉）；結案狀態回空陣列（選單 disabled） */
export function manualNextStatuses(current: ResumeStatus): ResumeStatus[] {
  return NEXT_STATUSES[current].filter((status) => status !== FORWARDED_STATUS);
}

/** 批次變更：所有已選履歷都能合法轉到的狀態；空陣列時選單 disabled 並提示「所選履歷狀態不同，無共同可變更狀態」 */
export function commonNextStatuses(currents: readonly ResumeStatus[]): ResumeStatus[] {
  if (currents.length === 0) {
    return [];
  }
  const [first, ...rest] = currents;
  return manualNextStatuses(first).filter((status) =>
    rest.every((current) => manualNextStatuses(current).includes(status)),
  );
}
