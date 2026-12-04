// 目前使用者。所有取得使用者的地方一律經過這個 hook，不直接寫死角色。
import { useCallback, useSyncExternalStore } from 'react';
import type { Role } from './roles';

export interface CurrentUser {
  id: string;
  name: string;
  role: Role;
}

export interface UseCurrentUserResult {
  user: CurrentUser;
  /** 僅開發用：切換角色。正式版移除 */
  setDevRole: (role: Role) => void;
}

// 本次為寫死的開發帳號；正式版改由 auth API 取得
const DEV_USER: CurrentUser = {
  id: 'dev-user',
  name: '開發帳號',
  role: 'admin',
};

// 模組層級的共用狀態，讓 Header 切換角色後，側邊選單、路由守門等同步更新
let currentUser: CurrentUser = DEV_USER;
const listeners = new Set<() => void>();

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function getSnapshot(): CurrentUser {
  return currentUser;
}

function updateCurrentUser(next: CurrentUser): void {
  currentUser = next;
  listeners.forEach((listener) => listener());
}

export function useCurrentUser(): UseCurrentUserResult {
  const user = useSyncExternalStore(subscribe, getSnapshot);

  const setDevRole = useCallback((role: Role) => {
    // 僅開發用，正式版移除
    updateCurrentUser({ ...currentUser, role });
  }, []);

  return { user, setDevRole };
}
