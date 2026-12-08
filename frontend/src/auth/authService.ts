// 登入服務。頁面只透過 authService 介面登入，AUTH_MODE 決定實作。
import { ApiError, apiRequest } from '../api/client';
import { AUTH_MODE } from './authConfig';
import { MOCK_ACCOUNTS } from './mockAccounts';
import { ROLES, type Role } from './roles';
import type { CurrentUser } from './types';

/** 帳號或密碼錯誤：不提示哪一項錯，避免被試出帳號 */
export const INVALID_CREDENTIALS_MESSAGE = '帳號或密碼錯誤';
export const SERVER_BUSY_MESSAGE = '系統忙碌，請稍後再試';

const MOCK_DELAY_MS = 300;

export type AuthErrorCode =
  | 'INVALID_CREDENTIALS'
  | 'ACCOUNT_LOCKED'
  | 'LOGIN_RATE_LIMITED'
  | 'SERVER_BUSY'
  | 'NOT_IMPLEMENTED';

export class AuthError extends Error {
  readonly code: AuthErrorCode;

  constructor(code: AuthErrorCode, message: string) {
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

// 後端回傳的使用者格式（見 backend/features/auth/router.py 的 UserOut）
interface ApiUser {
  id: number;
  name: string;
  role: string;
  department: string | null;
}

interface MeResponse {
  user: ApiUser;
}

function isRole(value: string): value is Role {
  return (ROLES as readonly string[]).includes(value);
}

function toCurrentUser(user: ApiUser): CurrentUser {
  if (!isRole(user.role)) {
    throw new AuthError('SERVER_BUSY', SERVER_BUSY_MESSAGE);
  }
  return { id: String(user.id), name: user.name, role: user.role };
}

/** 把 API 錯誤轉成登入頁看得懂的錯誤：已知錯誤碼保留後端訊息，網路與 5xx 統一為「系統忙碌」 */
const KNOWN_LOGIN_ERROR_CODES: readonly AuthErrorCode[] = [
  'INVALID_CREDENTIALS',
  'ACCOUNT_LOCKED',
  'LOGIN_RATE_LIMITED',
];

function toAuthError(error: unknown): AuthError {
  if (error instanceof ApiError && error.status > 0 && error.status < 500) {
    const known = KNOWN_LOGIN_ERROR_CODES.find((code) => code === error.code);
    if (known !== undefined) {
      return new AuthError(known, error.message);
    }
  }
  // 連不上後端（status 0）與伺服器錯誤分開說明，方便判斷是哪一段出問題
  if (error instanceof ApiError && error.status === 0) {
    return new AuthError('SERVER_BUSY', '無法連線到後端，請確認後端服務已啟動（uvicorn，埠 8000）');
  }
  if (error instanceof ApiError && error.status >= 500) {
    return new AuthError('SERVER_BUSY', `伺服器錯誤（${error.status}），請查看後端終端機的紀錄`);
  }
  return new AuthError('SERVER_BUSY', SERVER_BUSY_MESSAGE);
}

const apiAuthService: AuthService = {
  async login(email, password) {
    try {
      const body = await apiRequest<MeResponse>('/auth/login', {
        method: 'POST',
        body: { email, password },
      });
      return toCurrentUser(body.user);
    } catch (error) {
      throw toAuthError(error);
    }
  },

  async logout() {
    try {
      await apiRequest<undefined>('/auth/logout', { method: 'POST' });
    } catch {
      // 登出失敗仍清除前端狀態（AuthProvider 已先清除），不影響使用者
    }
  },

  async getCurrentUser() {
    try {
      const body = await apiRequest<MeResponse>('/auth/me');
      return toCurrentUser(body.user);
    } catch (error) {
      // 未登入或閒置逾時：沒有使用者，回 null 讓 RequireAuth 導向登入頁
      if (error instanceof ApiError && error.status === 401) {
        return null;
      }
      throw error;
    }
  },
};

export const authService: AuthService = AUTH_MODE === 'mock' ? mockAuthService : apiAuthService;
