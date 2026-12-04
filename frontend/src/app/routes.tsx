// 路由表：唯一登記處。每個頁面允許的角色寫在這裡，頁面內不判斷角色。
import { createBrowserRouter, Navigate } from 'react-router-dom';
import { RequireRole } from '../auth/RequireRole';
import { useCurrentUser } from '../auth/useCurrentUser';
import { AppLayout } from '../layout/AppLayout';
import { AdminJobsPage } from '../pages/admin/jobs';
import { ArchivedPage } from '../pages/archived';
import { DashboardPage } from '../pages/dashboard';
import { ForbiddenPage } from '../pages/forbidden';
import { LoginPage } from '../pages/login';
import { NotFoundPage } from '../pages/not-found';
import { ResumeDetailPage } from '../pages/resume-detail';
import { ResumesPage } from '../pages/resumes';
import { getHomeTarget } from './homePath';

/** 首頁只給 admin、recruiter；其他角色（manager）導向自己的落地頁 */
function HomeRedirect() {
  const { user } = useCurrentUser();
  return <Navigate to={getHomeTarget(user.role).path} replace />;
}

export const router = createBrowserRouter([
  {
    // 不需登入、不顯示選單與 Header
    path: '/login',
    element: <LoginPage />,
  },
  {
    // 以下皆在 AppLayout 內（保留選單與 Header）
    element: <AppLayout />,
    children: [
      {
        path: '/',
        element: (
          <RequireRole roles={['admin', 'recruiter']} fallback={<HomeRedirect />}>
            <DashboardPage />
          </RequireRole>
        ),
      },
      {
        path: '/resumes',
        element: (
          <RequireRole>
            <ResumesPage />
          </RequireRole>
        ),
      },
      {
        path: '/resumes/:id',
        element: (
          <RequireRole>
            <ResumeDetailPage />
          </RequireRole>
        ),
      },
      {
        path: '/archived',
        element: (
          <RequireRole roles={['admin', 'recruiter']}>
            <ArchivedPage />
          </RequireRole>
        ),
      },
      {
        path: '/admin',
        element: <Navigate to="/admin/jobs" replace />,
      },
      {
        path: '/admin/jobs',
        element: (
          <RequireRole roles={['admin']}>
            <AdminJobsPage />
          </RequireRole>
        ),
      },
      {
        // 直接開啟的無權限頁
        path: '/403',
        element: <ForbiddenPage />,
      },
      {
        path: '*',
        element: <NotFoundPage />,
      },
    ],
  },
]);
