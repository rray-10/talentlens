// 示範帳號（第一階段假資料登入）。Email 一律為小寫。
// 密碼只檢查「不可為空」，任何非空字串都可通過。
import type { Role } from './roles';

export interface MockAccount {
  id: string;
  email: string;
  name: string;
  role: Role;
}

/** 示範帳號的密碼（交付包的展示密碼）。登入頁的展示按鈕會自動填入。 */
export const MOCK_PASSWORD = 'TalentLens2026';

export const MOCK_ACCOUNTS: readonly MockAccount[] = [
  { id: 'mock-admin', email: 'admin@demo', name: '示範管理員', role: 'admin' },
  { id: 'mock-recruiter', email: 'recruiter@demo', name: '示範招募專員', role: 'recruiter' },
  { id: 'mock-manager', email: 'manager@demo', name: '示範用人主管', role: 'manager' },
];
