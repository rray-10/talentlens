// 登入狀態的 Context。取代原本模組層級的全域變數。
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { setUnauthorizedHandler } from '../api/client';
import { authService } from './authService';
import type { CurrentUser } from './types';

/** 登入狀態結束的原因，登入頁據此顯示提示；對應 URL 參數 reason= */
export type SessionEndReason = 'idle' | 'password_reset' | 'disabled';

/** 後端錯誤碼 → 登入狀態結束的原因；其他錯誤碼不顯示提示 */
function reasonFromCode(code: string): SessionEndReason | null {
  switch (code) {
    case 'SESSION_IDLE_TIMEOUT':
      return 'idle';
    case 'SESSION_PASSWORD_RESET':
      return 'password_reset';
    case 'SESSION_DISABLED':
      return 'disabled';
    default:
      return null;
  }
}

export interface AuthContextValue {
  user: CurrentUser | null;
  /** 是否已完成啟動時的登入狀態檢查 */
  isReady: boolean;
  /** 最近一次登入狀態結束的原因，登入頁要顯示對應提示 */
  sessionEndReason: SessionEndReason | null;
  login: (email: string, password: string) => Promise<CurrentUser>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [isReady, setIsReady] = useState(false);
  const [sessionEndReason, setSessionEndReason] = useState<SessionEndReason | null>(null);

  // 啟動時還原登入狀態
  useEffect(() => {
    let cancelled = false;
    authService
      .getCurrentUser()
      .catch(() => null)
      .then((current) => {
        if (!cancelled) {
          setUser(current);
          setIsReady(true);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // 收到 401：清除使用者狀態並記下原因（閒置、密碼重設、停用）。RequireAuth 會導向 /login?reason=…
  useEffect(() => {
    setUnauthorizedHandler((code) => {
      setUser(null);
      setSessionEndReason(reasonFromCode(code));
    });
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const current = await authService.login(email, password);
    setSessionEndReason(null);
    setUser(current);
    return current;
  }, []);

  const logout = useCallback(async () => {
    // 先清除狀態，避免內頁在登出過程中再次渲染
    setUser(null);
    await authService.logout();
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, isReady, sessionEndReason, login, logout }),
    [user, isReady, sessionEndReason, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/** 不檢查 user 是否為 null，供登入頁與 RequireAuth 使用 */
export function useAuthContext(): AuthContextValue {
  const value = useContext(AuthContext);
  if (value === null) {
    throw new Error('useAuthContext 必須在 AuthProvider 之內使用');
  }
  return value;
}
