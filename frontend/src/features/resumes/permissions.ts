// 履歷頁面的按鈕層級權限（只影響畫面；後端仍會再擋一次）
import type { Role } from '../../auth/roles';

/** 能變更狀態、加備註、批次操作、匯入：admin、recruiter。用人主管本版不開放履歷 */
export function canEditResumes(role: Role): boolean {
  return role === 'admin' || role === 'recruiter';
}
