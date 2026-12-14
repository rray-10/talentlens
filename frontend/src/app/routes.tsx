// 路由表：路徑與角色來自 routeConfig.ts，這裡只負責把頁面元件接上去。
import type { ReactNode } from 'react';
import { createBrowserRouter, Navigate } from 'react-router-dom';
import { RequireAuth } from '../auth/RequireAuth';
import { RequireRole } from '../auth/RequireRole';
import { useCurrentUser } from '../auth/useCurrentUser';
import { AppLayout } from '../layout/AppLayout';
import { AdminAccountsPage } from '../pages/admin/accounts';
import { AdminHistoryPage } from '../pages/admin/history';
import { AdminJobsPage } from '../pages/admin/jobs';
import { DevParseLogPage } from '../pages/dev/parse-log'; // DEV-PARSE-LOG 開發用（上線前移除）
import { ArchivedPage } from '../pages/archived';
import { DashboardPage } from '../pages/dashboard';
import { ForbiddenPage } from '../pages/forbidden';
import { LoginPage } from '../pages/login';
import { NotFoundPage } from '../pages/not-found';
import { ResumeDetailPage } from '../pages/resume-detail';
import { ResumesPage } from '../pages/resumes';
import { getHomeTarget } from './homePath';
import { getRoute, type RouteKey } from './routeConfig';

/** 首頁只給 admin、recruiter；其他角色（manager）導向自己的落地頁 */
function HomeRedirect() {
  const { user } = useCurrentUser();
  return <Navigate to={getHomeTarget(user.role).path} replace />;
}

/** 依 routeConfig 的角色設定包上守門 */
function guarded(key: RouteKey, element: ReactNode, fallback?: ReactNode) {
  return (
    <RequireRole roles={getRoute(key).roles} fallback={fallback}>
      {element}
    </RequireRole>
  );
}

export const router = createBrowserRouter([
  {
    // 不需登入、不顯示選單與 Header
    path: getRoute('login').path,
    element: <LoginPage />,
  },
  {
    // 以下皆需登入，並在 AppLayout 內（保留選單與 Header）
    element: (
      <RequireAuth>
        <AppLayout />
      </RequireAuth>
    ),
    children: [
      {
        path: getRoute('dashboard').path,
        element: guarded('dashboard', <DashboardPage />, <HomeRedirect />),
      },
      {
        path: getRoute('resumes').path,
        element: guarded('resumes', <ResumesPage />),
      },
      {
        path: getRoute('resumeDetail').path,
        element: guarded('resumeDetail', <ResumeDetailPage />),
      },
      {
        path: getRoute('archived').path,
        element: guarded('archived', <ArchivedPage />),
      },
      {
        // DEV-PARSE-LOG 開發用（上線前移除）
        path: getRoute('devParseLog').path,
        element: guarded('devParseLog', <DevParseLogPage />),
      },
      {
        // 別名：/admin 導向權限管理的預設分頁（不是獨立路由，不登記在 routeConfig）
        path: '/admin',
        element: <Navigate to={getRoute('adminAccounts').path} replace />,
      },
      {
        path: getRoute('adminAccounts').path,
        element: guarded('adminAccounts', <AdminAccountsPage />),
      },
      {
        path: getRoute('adminJobs').path,
        element: guarded('adminJobs', <AdminJobsPage />),
      },
      {
        path: getRoute('adminHistory').path,
        element: guarded('adminHistory', <AdminHistoryPage />),
      },
      {
        // 直接開啟的無權限頁
        path: getRoute('forbidden').path,
        element: <ForbiddenPage />,
      },
      {
        path: getRoute('notFound').path,
        element: <NotFoundPage />,
      },
    ],
  },
]);
