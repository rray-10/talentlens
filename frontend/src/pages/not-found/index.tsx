// P10 找不到頁面（前端 C）。未定義路徑與頁面層級 404 都顯示此頁，保留選單與 Header。
// 按鈕依角色回落地頁（規則在 app/homePath.ts）。
import { Button, Result } from 'antd';
import { useNavigate } from 'react-router-dom';
import { getHomeTarget } from '../../app/homePath';
import { useCurrentUser } from '../../auth/useCurrentUser';
import { PageHeader } from '../../components/PageHeader';

export function NotFoundPage() {
  const navigate = useNavigate();
  const { user } = useCurrentUser();
  const target = getHomeTarget(user.role);

  return (
    <>
      <PageHeader title="找不到頁面" />
      <Result
        status="404"
        title="找不到此頁面"
        subTitle="網址可能有誤，或此頁面已移除。"
        extra={
          <Button type="primary" onClick={() => navigate(target.path)}>
            {target.label}
          </Button>
        }
      />
    </>
  );
}
