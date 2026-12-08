// 測試用快速登入按鈕（只限開發模式，上線前移除本檔與登入頁的引用）。
// 只在 Vite 開發模式顯示（import.meta.env.DEV）；後端預設開啟對應的 API，設 TL_DEV_QUICK_LOGIN=0 才關閉。
import { useState } from 'react';
import { Alert, Button, Card, Space, Typography } from 'antd';
import { devLoginApi, type QuickLoginRole } from '../../api/devLogin';
import { ApiError } from '../../api/client';
import { getHomeTarget } from '../../app/homePath';

const ROLE_BUTTONS: { role: QuickLoginRole; label: string }[] = [
  { role: 'admin', label: '系統管理員' },
  { role: 'recruiter', label: '招募專員' },
  { role: 'manager', label: '用人主管' },
];

export function QuickLoginButtons() {
  const [busy, setBusy] = useState<QuickLoginRole | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const handleClick = async (role: QuickLoginRole) => {
    setMessage(null);
    setBusy(role);
    try {
      const result = await devLoginApi.quickLogin(role);
      // 整頁重新載入，讓登入狀態從新的 Cookie 重新讀取
      window.location.assign(getHomeTarget(result.user.role).path);
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        setMessage('快速登入未啟用：後端的 TL_DEV_QUICK_LOGIN 被設為 0，請移除該設定後重新啟動後端');
      } else {
        setMessage(error instanceof ApiError ? error.message : '快速登入失敗，請確認後端已啟動');
      }
      setBusy(null);
    }
  };

  return (
    <Card size="small" title="測試用快速登入（上線前移除）" style={{ marginTop: 24 }}>
      {message !== null ? <Alert type="error" showIcon message={message} style={{ marginBottom: 12 }} /> : null}
      <Space wrap>
        {ROLE_BUTTONS.map((item) => (
          <Button key={item.role} onClick={() => void handleClick(item.role)} loading={busy === item.role} disabled={busy !== null}>
            {item.label}
          </Button>
        ))}
      </Space>
      <Typography.Paragraph type="secondary" style={{ marginTop: 8, marginBottom: 0, fontSize: 12 }}>
        不需要密碼，直接以測試帳號登入。
      </Typography.Paragraph>
    </Card>
  );
}
