// 示範帳號（示範類模式才有）。密碼與後端 backend/features/demo/config.py 的 DEMO_PASSWORD 相同。
// 五個帳號的可見範圍不同：管理員看全部；招募專員看全部履歷；三位用人主管各自只看自己負責的職缺。
// 登入頁的按鈕只在 TL_MODE=demo 顯示（/api/demo/status 的 loginButtons）；presentation 模式要手動輸入。
export const DEMO_PASSWORD = 'demo-admin2026';

export const DEMO_ACCOUNTS: readonly { label: string; email: string }[] = [
  { label: '示範管理員', email: 'admin@demo.local' },
  { label: '示範招募專員', email: 'recruiter@demo.local' },
  { label: '示範用人主管（研發部）', email: 'manager@demo.local' },
  { label: '示範用人主管（業務部）', email: 'manager.sales@demo.local' },
  { label: '示範用人主管（行政部）', email: 'manager.admin@demo.local' },
];
