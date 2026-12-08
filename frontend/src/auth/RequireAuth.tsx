// 登入守門：未登入時導向 /login?next=目前網址，登入後回原網址（權限由 RequireRole 另外判斷）。
import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { LoadingBlock } from '../components/LoadingBlock';
import { useAuthContext } from './AuthProvider';

interface RequireAuthProps {
  children: ReactNode;
}

export function RequireAuth({ children }: RequireAuthProps) {
  const { user, isReady, sessionEndReason } = useAuthContext();
  const location = useLocation();

  if (!isReady) {
    return <LoadingBlock />;
  }

  if (user === null) {
    const next = encodeURIComponent(`${location.pathname}${location.search}${location.hash}`);
    const reason = sessionEndReason !== null ? `&reason=${sessionEndReason}` : '';
    return <Navigate to={`/login?next=${next}${reason}`} replace />;
  }

  return <>{children}</>;
}
