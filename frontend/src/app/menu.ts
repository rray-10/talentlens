// 側邊選單表：單一陣列，依角色過濾；不可見的項目不渲染（不用 disabled）
import type { Role } from '../auth/roles';

export interface MenuItem {
  key: string;
  label: string;
  path: string;
  roles: readonly Role[];
  /**
   * 反白判斷用的路徑前綴。例如 /admin 讓 /admin/* 都反白「權限管理」，
   * /resumes 讓 /resumes/:id 反白「履歷」。「/」只做完全比對。
   */
  activePrefix: string;
}

export const MENU_ITEMS: readonly MenuItem[] = [
  {
    key: 'dashboard',
    label: '首頁',
    path: '/',
    roles: ['admin', 'recruiter'],
    activePrefix: '/',
  },
  {
    key: 'resumes',
    label: '履歷',
    path: '/resumes',
    roles: ['admin', 'recruiter', 'manager'],
    activePrefix: '/resumes',
  },
  {
    key: 'archived',
    label: '已封存履歷',
    path: '/archived',
    roles: ['admin', 'recruiter'],
    activePrefix: '/archived',
  },
  {
    key: 'admin',
    label: '權限管理',
    path: '/admin/jobs',
    roles: ['admin'],
    activePrefix: '/admin',
  },
];

export function getVisibleMenuItems(role: Role): MenuItem[] {
  return MENU_ITEMS.filter((item) => item.roles.includes(role));
}

export function matchesPathPrefix(pathname: string, prefix: string): boolean {
  if (prefix === '/') {
    return pathname === '/';
  }
  return pathname === prefix || pathname.startsWith(`${prefix}/`);
}

export function findActiveMenuKey(pathname: string): string | undefined {
  return MENU_ITEMS.find((item) => matchesPathPrefix(pathname, item.activePrefix))?.key;
}
