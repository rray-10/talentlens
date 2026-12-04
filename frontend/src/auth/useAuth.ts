// 已登入後使用的 hook。只能在 RequireAuth 之內使用（user 為 null 時拋出錯誤）。
import { useAuthContext } from './AuthProvider';
import type { CurrentUser } from './types';

export interface UseAuthResult {
  user: CurrentUser;
  login: (email: string, password: string) => Promise<CurrentUser>;
  logout: () => Promise<void>;
}

export function useAuth(): UseAuthResult {
  const { user, login, logout } = useAuthContext();
  if (user === null) {
    throw new Error('useAuth 只能在 RequireAuth 之內使用');
  }
  return { user, login, logout };
}
