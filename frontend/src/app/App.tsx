// 全域 provider：Ant Design（繁中）、TanStack Query、登入狀態、路由
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ConfigProvider } from 'antd';
import zhTW from 'antd/locale/zh_TW';
import { RouterProvider } from 'react-router-dom';
import { AuthProvider } from '../auth/AuthProvider';
import { router } from './routes';
import { appTheme } from './theme';

const queryClient = new QueryClient();

export function App() {
  return (
    <ConfigProvider locale={zhTW} theme={appTheme}>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <RouterProvider router={router} />
        </AuthProvider>
      </QueryClientProvider>
    </ConfigProvider>
  );
}
