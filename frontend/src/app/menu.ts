// 側邊選單：由 routeConfig.ts 產生，依角色過濾；不可見的項目不渲染（不用 disabled）
import type { LucideIcon } from 'lucide-react';
import type { Role } from '../auth/roles';
import { ROUTE_CONFIG, type RouteKey } from './routeConfig';

export interface MenuItem {
  key: RouteKey;
  label: string;
  icon: LucideIcon;
  path: string;
  roles: readonly Role[];
  activePrefix: string;
}

export const MENU_ITEMS: readonly MenuItem[] = ROUTE_CONFIG.flatMap((route) =>
  route.menu !== undefined && route.roles !== undefined
    ? [
        {
          key: route.key,
          label: route.menu.label,
          icon: route.menu.icon,
          path: route.path,
          roles: route.roles,
          activePrefix: route.menu.activePrefix,
        },
      ]
    : [],
);

export function getVisibleMenuItems(role: Role): MenuItem[] {
  return MENU_ITEMS.filter((item) => item.roles.includes(role));
}

export function matchesPathPrefix(pathname: string, prefix: string): boolean {
  if (prefix === '/') {
    return pathname === '/';
  }
  return pathname === prefix || pathname.startsWith(`${prefix}/`);
}

export function findActiveMenuKey(pathname: string): RouteKey | undefined {
  return MENU_ITEMS.find((item) => matchesPathPrefix(pathname, item.activePrefix))?.key;
}
