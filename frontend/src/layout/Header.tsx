// 頂部列：左側系統名稱，右側使用者與角色
import { Layout, Select, Space, Typography } from 'antd';
import { ROLE_LABELS, ROLES, type Role } from '../auth/roles';
import { useCurrentUser } from '../auth/useCurrentUser';

const ROLE_OPTIONS = ROLES.map((role) => ({ value: role, label: ROLE_LABELS[role] }));

export function Header() {
  const { user, setDevRole } = useCurrentUser();

  return (
    <Layout.Header
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '0 24px',
        background: '#001529',
        color: '#fff',
      }}
    >
      <Typography.Title level={4} style={{ margin: 0, color: '#fff' }}>
        履歷信件篩選管理系統
      </Typography.Title>

      <Space size="large">
        <Typography.Text style={{ color: '#fff' }}>
          {user.name}（{ROLE_LABELS[user.role]}）
        </Typography.Text>

        {/* 僅開發用的角色切換：正式版移除 */}
        <Space size="small">
          <Typography.Text style={{ color: '#fff' }}>僅開發用</Typography.Text>
          <Select<Role>
            size="small"
            style={{ width: 140 }}
            value={user.role}
            options={ROLE_OPTIONS}
            onChange={setDevRole}
          />
        </Space>
      </Space>
    </Layout.Header>
  );
}
