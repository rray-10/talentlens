// 登入模式設定
// 'mock'：使用 mockAccounts.ts 的示範帳號（第一階段，假資料）。
// 'api'：之後接後端時改為 'api'，authService 會改用真正的登入服務；頁面與路由不需修改。
export const AUTH_MODE = 'mock' as const;

export type AuthMode = typeof AUTH_MODE;
