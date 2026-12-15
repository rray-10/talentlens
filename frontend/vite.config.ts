import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// 桌面基準 1366px；窄螢幕的水平捲動由 AppLayout 的 minWidth 處理
export default defineConfig({
  plugins: [react()],
  server: {
    // 開發時把 /api 轉給 FastAPI（uvicorn backend.main:app --port 8000）
    // 同源請求，Session Cookie 才能正確送出
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
});
