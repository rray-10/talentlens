import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// 桌面基準 1366px；窄螢幕的水平捲動由 AppLayout 的 minWidth 處理
export default defineConfig({
  plugins: [react()],
});
