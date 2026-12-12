// 路由設定：唯一登記處。每條路由只寫一次（路徑、允許角色、選單），
// routes.tsx 的守門、menu.ts 的側邊選單、登入頁的 next 權限判斷都從這裡產生。
import { Archive, FileText, LayoutDashboard, ShieldCheck, type LucideIcon } from 'lucide-react';
import { matchPath } from 'react-router-dom';
import { ROLES, type Role } from '../auth/roles';

export type RouteKey =
  | 'login'
  | 'dashboard'
  | 'resumes'
  | 'resumeDetail'
  | 'archived'
  | 'adminAccounts'
  | 'adminJobs'
  | 'adminTeams'
  | 'forbidden'
  | 'devParseLog' // DEV-PARSE-LOG 開發用（上線前移除）
  | 'notFound';

export interface RouteMenu {
  label: string;
  icon: LucideIcon;
  /** 反白判斷用的路徑前綴；「/」只做完全比對 */
  activePrefix: string;
}

export interface RouteEntry {
  key: RouteKey;
  path: string;
  /** 允許的角色；未設定代表不做角色守門（登入頁、無權限頁、找不到頁面） */
  roles?: readonly Role[];
  /** 有設定才會出現在側邊選單 */
  menu?: RouteMenu;
}

export const ROUTE_CONFIG: readonly RouteEntry[] = [
  { key: 'login', path: '/login' },
  {
    key: 'dashboard',
    path: '/',
    roles: ['admin', 'recruiter'],
    menu: { label: '首頁', icon: LayoutDashboard, activePrefix: '/' },
  },
  {
    key: 'resumes',
    path: '/resumes',
    roles: ROLES,
    menu: { label: '履歷', icon: FileText, activePrefix: '/resumes' },
  },
  { key: 'resumeDetail', path: '/resumes/:id', roles: ROLES },
  {
    key: 'archived',
    path: '/archived',
    roles: ['admin', 'recruiter'],
    menu: { label: '已封存履歷', icon: Archive, activePrefix: '/archived' },
  },
  // 權限管理有兩個分頁（帳號、職缺與負責人）；選單預設進「帳號」
  {
    key: 'adminAccounts',
    path: '/admin/accounts',
    roles: ['admin'],
    menu: { label: '權限管理', icon: ShieldCheck, activePrefix: '/admin' },
  },
  {
    key: 'adminJobs',
    path: '/admin/jobs',
    roles: ['admin'],
  },
  {
    key: 'adminTeams',
    path: '/admin/teams',
    roles: ['admin'],
  },
  // DEV-PARSE-LOG 開發用（上線前移除）
  { key: 'devParseLog', path: '/dev/parse-log', roles: ['admin'] },
  { key: 'forbidden', path: '/403' },
  { key: 'notFound', path: '*' },
];

export function getRoute(key: RouteKey): RouteEntry {
  const entry = ROUTE_CONFIG.find((route) => route.key === key);
  if (entry === undefined) {
    throw new Error(`未登記的路由：${key}`);
  }
  return entry;
}

/** 此角色是否可以進入這個路徑（用於登入後的 next）。未登記或不做角色守門的路徑一律回傳 false */
export function canAccessPath(pathname: string, role: Role): boolean {
  const entry = ROUTE_CONFIG.find(
    (route) => route.roles !== undefined && matchPath({ path: route.path, end: true }, pathname) !== null,
  );
  return entry?.roles?.includes(role) ?? false;
}
