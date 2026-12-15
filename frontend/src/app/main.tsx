// 應用程式入口
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource-variable/manrope';
import '@fontsource-variable/noto-sans-tc';
import { App } from './App';
import './global.css';

const rootElement = document.getElementById('root');
if (rootElement === null) {
  throw new Error('找不到 #root 元素');
}

createRoot(rootElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
