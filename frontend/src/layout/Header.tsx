// 頂部列：左側品牌（TalentLens），右側使用者姓名、角色與登出。樣式見 app/global.css。
import { Button, Layout, Space, Typography } from 'antd';
import { LogOut, Menu } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { getHomeTarget } from '../app/homePath';
import { useThemeMode } from '../app/ThemeModeProvider';
import { ROLE_LABELS } from '../auth/roles';
import { useAuth } from '../auth/useAuth';
import { Brand } from '../components/Brand';
import { ThemeToggle } from '../components/ThemeToggle';

export interface HeaderProps {
  /** 漢堡按鈕：展開或收合側邊選單 */
  onToggleMenu: () => void;
}

export function Header({ onToggleMenu }: HeaderProps) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { mode } = useThemeMode();
  const home = getHomeTarget(user.role);

  const handleLogout = () => {
    // 先導向登入頁，再清除登入狀態，避免守門元件把使用者導向 next
    navigate('/login', { replace: true });
    void logout();
  };

  return (
    <Layout.Header className="tl-header">
      <div className="tl-brand">
        <Button
          type="text"
          className="tl-menu-toggle"
          icon={<Menu size={20} aria-hidden="true" />}
          onClick={onToggleMenu}
          aria-label="切換側邊選單"
        />
        {/* 點 Logo 回到該角色的落地頁（用人主管為履歷列表） */}
        <Link to={home.path} className="tl-brand-link" aria-label={`TalentLens，${home.label}`}>
          <Brand background={mode} />
        </Link>
        <span className="tl-brand-subtitle">履歷信件篩選管理系統</span>
      </div>

      <Space size="large">
        <Typography.Text>
          {user.name}（{ROLE_LABELS[user.role]}）
        </Typography.Text>
        <Space size="small">
          <ThemeToggle />
          <Button type="text" icon={<LogOut size={16} aria-hidden="true" />} onClick={handleLogout}>
            登出
          </Button>
        </Space>
      </Space>
    </Layout.Header>
  );
}
