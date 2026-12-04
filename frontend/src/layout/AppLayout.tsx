// 共用版面：Header、側邊選單、內容區（<Outlet />）。尺寸與顏色由 app/theme.ts 提供。
import { Layout } from 'antd';
import { Outlet } from 'react-router-dom';
import { LAYOUT } from '../app/theme';
import { Header } from './Header';
import { SideMenu } from './SideMenu';

/** 桌面基準寬度；窄螢幕時允許水平捲動 */
const DESKTOP_BASE_WIDTH = 1366;

export function AppLayout() {
  return (
    <Layout style={{ minHeight: '100vh', minWidth: DESKTOP_BASE_WIDTH }}>
      <Header />
      <Layout>
        <Layout.Sider width={LAYOUT.siderWidth} className="tl-sider">
          <SideMenu />
        </Layout.Sider>
        <Layout.Content style={{ padding: LAYOUT.contentPadding }}>
          <Outlet />
        </Layout.Content>
      </Layout>
    </Layout>
  );
}
