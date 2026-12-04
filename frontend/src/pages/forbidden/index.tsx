// P09 無權限（前端 C）。權限不足時由 RequireRole 直接渲染，網址保持原路徑；
// 直接開啟 /403 時也會顯示此頁。按鈕依角色回落地頁（規則在 app/homePath.ts）。
import { Button, Result } from 'antd';
import { useNavigate } from 'react-router-dom';
import { getHomeTarget } from '../../app/homePath';
import { useCurrentUser } from '../../auth/useCurrentUser';
import { PageHeader } from '../../components/PageHeader';

export function ForbiddenPage() {
  const navigate = useNavigate();
  const { user } = useCurrentUser();
  const target = getHomeTarget(user.role);

  return (
    <>
      <PageHeader title="無權限" />
      <Result
        status="403"
        title="你沒有權限瀏覽此頁面"
        extra={
          <Button type="primary" onClick={() => navigate(target.path)}>
            {target.label}
          </Button>
        }
      />
    </>
  );
}
