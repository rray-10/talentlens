// 登入服務。頁面只透過 authService 介面登入，AUTH_MODE 決定實作。
// 之後接後端：只改 apiAuthService 的內部，頁面與路由不用改。
import { AUTH_MODE } from './authConfig';
import { MOCK_ACCOUNTS } from './mockAccounts';
import type { CurrentUser } from './types';

/** 帳號或密碼錯誤：不提示哪一項錯，避免被試出帳號 */
export const INVALID_CREDENTIALS_MESSAGE = '帳號或密碼錯誤';

const MOCK_DELAY_MS = 300;

export class AuthError extends Error {
  readonly code: 'INVALID_CREDENTIALS' | 'NOT_IMPLEMENTED';

  constructor(code: 'INVALID_CREDENTIALS' | 'NOT_IMPLEMENTED', message: string) {
    super(message);
    this.name = 'AuthError';
    this.code = code;
  }
}

export interface AuthService {
  login(email: string, password: string): Promise<CurrentUser>;
  logout(): Promise<void>;
  getCurrentUser(): Promise<CurrentUser | null>;
}

/** Email 不分大小寫，送出前去除前後空白並轉小寫 */
export function normalizeEmail(raw: string): string {
  return raw.trim().toLowerCase();
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

// 第一階段不做 sessionStorage：重新整理後需要重新登入
let mockSession: CurrentUser | null = null;

const mockAuthService: AuthService = {
  async login(email, password) {
    // 模擬網路延遲，讓「登入中…」狀態看得見
    await delay(MOCK_DELAY_MS);

    const account = MOCK_ACCOUNTS.find((item) => item.email === normalizeEmail(email));
    if (account === undefined || password.length === 0) {
      throw new AuthError('INVALID_CREDENTIALS', INVALID_CREDENTIALS_MESSAGE);
    }

    mockSession = { id: account.id, name: account.name, role: account.role };
    return { ...mockSession };
  },

  async logout() {
    mockSession = null;
  },

  async getCurrentUser() {
    return mockSession === null ? null : { ...mockSession };
  },
};

const apiAuthService: AuthService = {
  async login() {
    throw new AuthError('NOT_IMPLEMENTED', '尚未實作');
  },
  async logout() {
    throw new AuthError('NOT_IMPLEMENTED', '尚未實作');
  },
  async getCurrentUser() {
    throw new AuthError('NOT_IMPLEMENTED', '尚未實作');
  },
};

export const authService: AuthService = AUTH_MODE === 'mock' ? mockAuthService : apiAuthService;
