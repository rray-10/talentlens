// 頂部列：左側品牌（TalentLens），右側使用者姓名、角色與登出。背景色來自 app/theme.ts。
import { Button, Layout, Space, Typography } from 'antd';
import { useNavigate } from 'react-router-dom';
import { ROLE_LABELS } from '../auth/roles';
import { useAuth } from '../auth/useAuth';
import { BrandMark } from '../components/BrandMark';
import { BRAND } from '../app/theme';

export function Header() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    // 先導向登入頁，再清除登入狀態，避免守門元件把使用者導向 next
    navigate('/login', { replace: true });
    void logout();
  };

  return (
    <Layout.Header
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        color: BRAND.surface,
        // 底部青綠色細線，對應初稿的輔色點綴
        boxShadow: `inset 0 -2px 0 ${BRAND.accent}`,
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <BrandMark size={32} ringColor="#FFFFFF" />
        <div style={{ lineHeight: 1.2 }}>
          <Typography.Text strong style={{ display: 'block', fontSize: 18, color: BRAND.surface, letterSpacing: 0.5 }}>
            TalentLens
          </Typography.Text>
          <Typography.Text style={{ fontSize: 12, color: 'rgba(255,255,255,0.8)' }}>
            履歷信件篩選管理系統
          </Typography.Text>
        </div>
      </div>

      <Space size="large">
        <Typography.Text style={{ color: BRAND.surface }}>
          {user.name}（{ROLE_LABELS[user.role]}）
        </Typography.Text>
        <Button ghost size="small" onClick={handleLogout}>
          登出
        </Button>
      </Space>
    </Layout.Header>
  );
}
