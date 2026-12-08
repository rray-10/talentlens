// 共用版面：Header、側邊選單、內容區（<Outlet />）。尺寸與顏色由 app/theme.ts 提供。
import { useState } from 'react';
import { Layout } from 'antd';
import { Outlet } from 'react-router-dom';
import { LAYOUT } from '../app/theme';
import { Header } from './Header';
import { SideMenu } from './SideMenu';

/**
 * 支援寬度：筆電（1280 起）與桌機（1920 以上皆可）。
 * 低於 1024 不支援，整頁以水平捲動呈現，不另做手機版面（見 ARCHITECTURE.md 第 20 節）。
 */
const SUPPORTED_MIN_WIDTH = 1024;

export function AppLayout() {
  // 寬度小於 1200（breakpoint="xl"）時側邊選單自動收合成圖示；
  // 使用者可用標題列左側的漢堡按鈕隨時展開或收合
  const [collapsed, setCollapsed] = useState(false);

  return (
    <Layout style={{ minHeight: '100vh', minWidth: SUPPORTED_MIN_WIDTH }}>
      <Header onToggleMenu={() => setCollapsed((value) => !value)} />
      <Layout>
        <Layout.Sider
          className="tl-sider"
          width={LAYOUT.siderWidth}
          collapsedWidth={LAYOUT.siderCollapsedWidth}
          trigger={null}
          collapsed={collapsed}
          onCollapse={setCollapsed}
          breakpoint="xl"
        >
          <SideMenu collapsed={collapsed} />
        </Layout.Sider>
        <Layout.Content className="tl-content">
          <Outlet />
        </Layout.Content>
      </Layout>
    </Layout>
  );
}
