// 登入模式設定
// 'mock'：使用 mockAccounts.ts 的示範帳號（假資料，僅供無後端時展示）。
// 'api'：呼叫後端 /api/auth/*（正式模式）。頁面與路由不需修改。
export type AuthMode = 'mock' | 'api';

export const AUTH_MODE: AuthMode = 'api';
