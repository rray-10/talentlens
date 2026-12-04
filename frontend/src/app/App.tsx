// 全域 provider：深淺模式與 Ant Design（繁中）、TanStack Query、登入狀態、路由
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { RouterProvider } from 'react-router-dom';
import { AuthProvider } from '../auth/AuthProvider';
import { router } from './routes';
import { ThemeModeProvider } from './ThemeModeProvider';

const queryClient = new QueryClient();

export function App() {
  return (
    <ThemeModeProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <RouterProvider router={router} />
        </AuthProvider>
      </QueryClientProvider>
    </ThemeModeProvider>
  );
}
