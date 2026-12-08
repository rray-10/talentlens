import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// 桌面基準 1366px；窄螢幕的水平捲動由 AppLayout 的 minWidth 處理
export default defineConfig({
  plugins: [react()],
  server: {
    // 開發時把 /api/* 轉到後端（uvicorn backend.main:app，預設 8000），去掉 /api 前綴。
    // 沒有這段時，/api 會被 Vite 當成前端頁面，回傳 index.html。
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
});
