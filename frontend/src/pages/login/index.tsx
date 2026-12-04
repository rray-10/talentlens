// P01 登入（前端 C）。本次只放空頁面，表單與真正的 auth 待開發。
import { Typography } from 'antd';
import { PageHeader } from '../../components/PageHeader';

export function LoginPage() {
  return (
    <div style={{ maxWidth: 960, margin: '48px auto', padding: 24 }}>
      <PageHeader title="登入" />
      <Typography.Paragraph>待開發</Typography.Paragraph>
    </div>
  );
}
