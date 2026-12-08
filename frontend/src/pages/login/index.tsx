// P01 登入（前端 C）。第一階段：假資料登入，見 auth/authService.ts。
import { useRef, useState } from 'react';
import { Alert, Button, Card, Form, Input, Space, Typography } from 'antd';
import { ArrowRight } from 'lucide-react';
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { getHomeTarget } from '../../app/homePath';
import { canAccessPath } from '../../app/routeConfig';
import { AuthError, normalizeEmail } from '../../auth/authService';
import { AUTH_MODE } from '../../auth/authConfig';
import { useAuthContext } from '../../auth/AuthProvider';
import { MOCK_ACCOUNTS, MOCK_PASSWORD } from '../../auth/mockAccounts';
import { parseSafeNext } from '../../auth/safeNext';
import { ROLE_LABELS, type Role } from '../../auth/roles';
import { Brand } from '../../components/Brand';
import { LoadingBlock } from '../../components/LoadingBlock';
import { PageHeader } from '../../components/PageHeader';
import { ThemeToggle } from '../../components/ThemeToggle';

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+$/;

interface LoginFormValues {
  email: string;
  password: string;
}

/** 登入成功後的去處：next 有效且該角色有權限時回 next，否則回落地頁 */
function resolvePostLoginPath(next: string | null, role: Role): string {
  if (next !== null && canAccessPath(next.split(/[?#]/)[0], role)) {
    return next;
  }
  return getHomeTarget(role).path;
}

function validateEmail(_rule: unknown, value: string | undefined): Promise<void> {
  const trimmed = (value ?? '').trim();
  if (trimmed === '') {
    return Promise.reject(new Error('請輸入 Email'));
  }
  if (!EMAIL_PATTERN.test(trimmed)) {
    return Promise.reject(new Error('Email 格式不正確'));
  }
  return Promise.resolve();
}

export function LoginPage() {
  const { user, isReady, login } = useAuthContext();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [form] = Form.useForm<LoginFormValues>();
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  // 登入成功的瞬間 user 會先更新；此 ref 避免「已登入就導向落地頁」搶先於 next 導向執行
  const loggingInRef = useRef(false);
  const next = parseSafeNext(searchParams.get('next'));

  if (!isReady) {
    return <LoadingBlock />;
  }

  if (user !== null && !loggingInRef.current) {
    return <Navigate to={getHomeTarget(user.role).path} replace />;
  }

  const handleFinish = async (values: LoginFormValues) => {
    setErrorMessage(null);
    setSubmitting(true);
    loggingInRef.current = true;
    try {
      const current = await login(normalizeEmail(values.email), values.password);
      navigate(resolvePostLoginPath(next, current.role), { replace: true });
    } catch (error) {
      loggingInRef.current = false;
      setErrorMessage(error instanceof AuthError ? error.message : '登入失敗，請稍後再試');
      form.setFieldValue('password', '');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="tl-login">
      <section className="tl-login-brand">
        <Brand background="dark" width={230} />
        <h1>
          履歷信件篩選
          <br />
          管理系統
        </h1>
      </section>

      <section className="tl-login-main">
        <div className="tl-login-form">
          <PageHeader title="登入" extra={<ThemeToggle />} />

          {errorMessage !== null ? (
            <Alert type="error" showIcon message={errorMessage} style={{ marginBottom: 16 }} />
          ) : null}

          <Form<LoginFormValues>
            form={form}
            layout="vertical"
            autoComplete="off"
            onFinish={handleFinish}
          >
            <Form.Item name="email" label="Email" required rules={[{ validator: validateEmail }]}>
              <Input autoFocus autoComplete="username" />
            </Form.Item>

            <Form.Item name="password" label="密碼" rules={[{ required: true, message: '請輸入密碼' }]}>
              <Input.Password autoComplete="current-password" />
            </Form.Item>

            <Button
              type="primary"
              htmlType="submit"
              block
              disabled={submitting}
              icon={<ArrowRight size={16} aria-hidden="true" />}
            >
              {submitting ? '登入中…' : '登入'}
            </Button>
          </Form>

          {AUTH_MODE === 'mock' ? (
            <Card size="small" title="開發用示範帳號（點選即自動填入）" style={{ marginTop: 24 }}>
              <Space direction="vertical" size={8} style={{ width: '100%' }}>
                {MOCK_ACCOUNTS.map((account) => (
                  <Button
                    key={account.email}
                    block
                    style={{ height: 'auto', padding: '8px 12px', textAlign: 'left' }}
                    onClick={() => {
                      form.setFieldsValue({ email: account.email, password: MOCK_PASSWORD });
                      setErrorMessage(null);
                    }}
                  >
                    <span style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start' }}>
                      <span style={{ fontWeight: 700 }}>{ROLE_LABELS[account.role]}</span>
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        {account.email}
                      </Typography.Text>
                    </span>
                  </Button>
                ))}
              </Space>
            </Card>
          ) : null}
        </div>
      </section>
    </main>
  );
}
