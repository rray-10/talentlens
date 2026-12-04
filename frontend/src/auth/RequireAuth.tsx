// 登入守門（佔位）：本次尚未接登入，所有人視為已登入，直接渲染內容。
// 第一階段假資料版：未登入時導向 /login?next=目前網址。
// 之後接登入時，只改這個檔案，路由表（app/routes.tsx）不用動。
import type { ReactNode } from 'react';

interface RequireAuthProps {
  children: ReactNode;
}

export function RequireAuth({ children }: RequireAuthProps) {
  return <>{children}</>;
}
