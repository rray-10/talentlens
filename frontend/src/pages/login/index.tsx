// P01 登入（前端 C）。第一階段：假資料登入，見 auth/authService.ts。
import { useRef, useState } from 'react';
import { Alert, Button, Card, Form, Input, Typography } from 'antd';
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { getHomeTarget } from '../../app/homePath';
import { canAccessPath } from '../../app/routeConfig';
import { BRAND } from '../../app/theme';
import { AuthError, normalizeEmail } from '../../auth/authService';
import { AUTH_MODE } from '../../auth/authConfig';
import { useAuthContext } from '../../auth/AuthProvider';
import { MOCK_ACCOUNTS } from '../../auth/mockAccounts';
import { parseSafeNext } from '../../auth/safeNext';
import { ROLE_LABELS, type Role } from '../../auth/roles';
import { BrandMark } from '../../components/BrandMark';
import { LoadingBlock } from '../../components/LoadingBlock';
import { PageHeader } from '../../components/PageHeader';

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
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        background: BRAND.canvas,
        padding: 24,
      }}
    >
      <div
        style={{
          display: 'flex',
          width: 880,
          maxWidth: '100%',
          minHeight: 480,
          background: BRAND.surface,
          borderRadius: 16,
          overflow: 'hidden',
          boxShadow: '0 12px 40px rgba(15, 59, 140, 0.12)',
        }}
      >
        {/* 左側品牌區：對應初稿的登入頁構圖 */}
        <div
          style={{
            flex: 1,
            padding: 40,
            color: BRAND.surface,
            background: `linear-gradient(135deg, ${BRAND.primary}, ${BRAND.primaryDark})`,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <BrandMark size={40} ringColor="#FFFFFF" />
            <span style={{ fontSize: 22, fontWeight: 700, letterSpacing: 0.5 }}>TalentLens</span>
          </div>
          <div>
            <div style={{ fontSize: 26, fontWeight: 700 }}>看見人才的真實價值</div>
            <div style={{ marginTop: 8, opacity: 0.85 }}>以數據洞察能力，找到更適配的人才。</div>
            <div style={{ width: 40, height: 3, marginTop: 20, borderRadius: 2, background: BRAND.accent }} />
          </div>
        </div>

        {/* 右側表單區 */}
        <div style={{ flex: 1, padding: 40 }}>
          <PageHeader title="登入" />

          {errorMessage !== null ? (
            <Alert type="error" showIcon message={errorMessage} style={{ marginBottom: 16 }} />
          ) : null}

          <Form<LoginFormValues>
            form={form}
            layout="vertical"
            autoComplete="off"
            onFinish={handleFinish}
          >
            <Form.Item name="email" label="Email" rules={[{ validator: validateEmail }]}>
              <Input autoFocus autoComplete="username" />
            </Form.Item>

            <Form.Item name="password" label="密碼" rules={[{ required: true, message: '請輸入密碼' }]}>
              <Input.Password autoComplete="current-password" />
            </Form.Item>

            <Button type="primary" htmlType="submit" block disabled={submitting}>
              {submitting ? '登入中…' : '登入'}
            </Button>
          </Form>

          {AUTH_MODE === 'mock' ? (
            <Card size="small" title="開發用示範帳號（密碼任填）" style={{ marginTop: 24 }}>
              {MOCK_ACCOUNTS.map((account) => (
                <div key={account.email} style={{ marginBottom: 4 }}>
                  <Typography.Text code>{account.email}</Typography.Text>
                  <Typography.Text>
                    {' '}
                    {ROLE_LABELS[account.role]}（{account.name}）
                  </Typography.Text>
                </div>
              ))}
            </Card>
          ) : null}
        </div>
      </div>
    </div>
  );
}
