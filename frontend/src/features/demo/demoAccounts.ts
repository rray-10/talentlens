// 示範帳號（只在示範版顯示）。密碼與後端 backend/features/demo/config.py 的 DEMO_PASSWORD 相同。
// 地端版的後端 /api/demo/status 回 enabled=false，登入頁不會出現這些按鈕。
export const DEMO_PASSWORD = 'TalentLens-Demo-2026';

export const DEMO_ACCOUNTS: readonly { label: string; email: string }[] = [
  { label: '示範管理員', email: 'admin@demo.local' },
  { label: '示範招募專員', email: 'recruiter@demo.local' },
  { label: '示範用人主管', email: 'manager@demo.local' },
];
