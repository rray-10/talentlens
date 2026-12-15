// 角色守門：權限不足時直接渲染無權限頁（P09），網址保持原路徑，不 redirect
import type { ReactNode } from 'react';
import { ForbiddenPage } from '../pages/forbidden';
import type { Role } from './roles';
import { useCurrentUser } from './useCurrentUser';

interface RequireRoleProps {
  /** 允許的角色；未指定代表所有人皆可進入 */
  roles?: readonly Role[];
  /** 權限不足時改為渲染的內容；預設為無權限頁（P09） */
  fallback?: ReactNode;
  children: ReactNode;
}

export function RequireRole({ roles, fallback, children }: RequireRoleProps) {
  const { user } = useCurrentUser();

  if (roles !== undefined && !roles.includes(user.role)) {
    return <>{fallback ?? <ForbiddenPage />}</>;
  }

  return <>{children}</>;
}
