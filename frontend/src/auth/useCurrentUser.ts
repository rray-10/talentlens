// 目前使用者。所有取得使用者的地方一律經過這個 hook，不直接寫死角色。
import { useAuth } from './useAuth';
import type { CurrentUser } from './types';

export type { CurrentUser } from './types';

export interface UseCurrentUserResult {
  user: CurrentUser;
}

export function useCurrentUser(): UseCurrentUserResult {
  const { user } = useAuth();
  return { user };
}
