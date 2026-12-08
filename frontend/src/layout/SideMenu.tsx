// 側邊選單：依角色過濾（app/menu.ts），目前路由對應的項目反白
import { Menu, type MenuProps } from 'antd';
import { useLocation, useNavigate } from 'react-router-dom';
import { findActiveMenuKey, getVisibleMenuItems } from '../app/menu';
import { useCurrentUser } from '../auth/useCurrentUser';

export interface SideMenuProps {
  /** 側邊選單收合時只顯示圖示（Menu inlineCollapsed） */
  collapsed?: boolean;
}

export function SideMenu({ collapsed = false }: SideMenuProps) {
  const { user } = useCurrentUser();
  const { pathname } = useLocation();
  const navigate = useNavigate();

  const visibleItems = getVisibleMenuItems(user.role);
  const activeKey = findActiveMenuKey(pathname);

  const items: MenuProps['items'] = visibleItems.map((item) => ({
    key: item.key,
    label: item.label,
    icon: <item.icon size={18} aria-hidden="true" />,
  }));

  const handleClick: MenuProps['onClick'] = ({ key }) => {
    const target = visibleItems.find((item) => item.key === key);
    if (target !== undefined) {
      navigate(target.path);
    }
  };

  return (
    <Menu
      mode="inline"
      inlineCollapsed={collapsed}
      style={{ borderInlineEnd: 0, height: '100%' }}
      items={items}
      selectedKeys={activeKey !== undefined ? [activeKey] : []}
      onClick={handleClick}
    />
  );
}
