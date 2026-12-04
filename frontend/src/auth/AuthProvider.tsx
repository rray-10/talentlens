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

export interface AuthContextValue {
  user: CurrentUser | null;
  /** 是否已完成啟動時的登入狀態檢查 */
  isReady: boolean;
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

  // 收到 401：清除使用者狀態；RequireAuth 會導向 /login?next=目前網址
  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null);
    });
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const current = await authService.login(email, password);
    setUser(current);
    return current;
  }, []);

  const logout = useCallback(async () => {
    // 先清除狀態，避免內頁在登出過程中再次渲染
    setUser(null);
    await authService.logout();
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, isReady, login, logout }),
    [user, isReady, login, logout],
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
