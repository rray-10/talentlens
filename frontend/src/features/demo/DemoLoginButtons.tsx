// 示範版登入按鈕（僅供測試用）：點選後自動填入示範帳號與密碼，並走正式的登入流程送出。
// 只有後端 /api/demo/status 的 loginButtons 為 true（TL_MODE=demo）時才顯示。
import { useEffect, useState } from 'react';
import { Button, Card, Space, Typography } from 'antd';
import { apiRequest } from '../../api/client';
import { DEMO_ACCOUNTS } from './demoAccounts';

interface DemoLoginButtonsProps {
  onPick: (email: string) => void;
}

export function DemoLoginButtons({ onPick }: DemoLoginButtonsProps) {
  const [enabled, setEnabled] = useState(false);

  useEffect(() => {
    let active = true;
    apiRequest<{ loginButtons: boolean }>('/demo/status')
      .then((result) => {
        if (active) setEnabled(result.loginButtons);
      })
      .catch(() => {
        if (active) setEnabled(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (!enabled) {
    return null;
  }

  return (
    <Card size="small" title="示範帳號（僅供測試用）" style={{ marginTop: 24 }}>
      <Space wrap>
        {DEMO_ACCOUNTS.map((account) => (
          <Button key={account.email} onClick={() => onPick(account.email)}>
            {account.label}
          </Button>
        ))}
      </Space>
      <Typography.Paragraph type="secondary" style={{ marginTop: 8, marginBottom: 0, fontSize: 12 }}>
        資料皆為虛構，會定期重置。點選即自動填入帳號與密碼並登入。
      </Typography.Paragraph>
    </Card>
  );
}
