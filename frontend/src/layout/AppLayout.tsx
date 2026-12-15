// 共用版面：側邊選單（頂部為漢堡鈕）、Header、內容區（<Outlet />）。尺寸與顏色由 app/theme.ts 提供。
import { useEffect, useState } from 'react';
import { Button, Layout } from 'antd';
import { Menu } from 'lucide-react';
import { Outlet } from 'react-router-dom';
import { LAYOUT } from '../app/theme';
import { Header } from './Header';
import { SideMenu } from './SideMenu';

/**
 * 支援寬度：筆電（1280 起）與桌機（1920 以上皆可）。
 * 低於 1024 不支援，整頁以水平捲動呈現，不另做手機版面（見 ARCHITECTURE.md 第 20 節）。
 */
const SUPPORTED_MIN_WIDTH = 1024;

/** 寬度低於此值（筆電）預設收合，避免內容區被擠壓而需要水平捲動 */
const WIDE_SCREEN_QUERY = '(min-width: 1600px)';

export function AppLayout() {
  // 預設：寬螢幕展開、筆電收合；使用者可用側欄頂部的漢堡鈕手動切換。
  // 跨過寬度門檻時會重新套用預設值。
  const [collapsed, setCollapsed] = useState(
    () => !window.matchMedia(WIDE_SCREEN_QUERY).matches,
  );

  useEffect(() => {
    const mql = window.matchMedia(WIDE_SCREEN_QUERY);
    const handleChange = (event: MediaQueryListEvent) => setCollapsed(!event.matches);
    mql.addEventListener('change', handleChange);
    return () => mql.removeEventListener('change', handleChange);
  }, []);

  return (
    <Layout style={{ minHeight: '100vh', minWidth: SUPPORTED_MIN_WIDTH }}>
      <Header />
      <Layout>
        <Layout.Sider
          className="tl-sider"
          width={LAYOUT.siderWidth}
          collapsedWidth={LAYOUT.siderCollapsedWidth}
          trigger={null}
          collapsed={collapsed}
        >
          <Button
            type="text"
            className="tl-menu-toggle"
            icon={<Menu size={20} aria-hidden="true" />}
            onClick={() => setCollapsed((value) => !value)}
            aria-label="切換側邊選單"
          />
          <SideMenu collapsed={collapsed} />
        </Layout.Sider>
        <Layout.Content className="tl-content">
          <Outlet />
        </Layout.Content>
      </Layout>
    </Layout>
  );
}
