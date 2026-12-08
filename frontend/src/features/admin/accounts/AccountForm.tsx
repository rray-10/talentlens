// 帳號表單：新增與編輯共用。展開於列表上方，同時只開一份（由頁面控制）。
import { useState } from 'react';
import { Alert, Button, Card, Form, Input, Select, Space } from 'antd';
import { useQuery } from '@tanstack/react-query';
import { accountsApi, type Account, type AccountRole } from '../../../api/accounts';
import { ApiError } from '../../../api/client';
import { lookupApi } from '../../../api/lookup';
import { ROLE_LABELS } from '../../../auth/roles';

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const SERVER_BUSY = '系統忙碌，請稍後再試';

interface AccountFormValues {
  name: string;
  email: string;
  role: AccountRole;
  department_id?: number;
}

export interface AccountFormProps {
  mode: 'create' | 'edit';
  initial?: Account;
  onSaved: (account: Account, issuedPassword: string | null) => void;
  onCancel: () => void;
  onDirtyChange: (dirty: boolean) => void;
}

const ROLE_OPTIONS = (Object.keys(ROLE_LABELS) as AccountRole[]).map((role) => ({
  value: role,
  label: ROLE_LABELS[role],
}));

export function AccountForm({ mode, initial, onSaved, onCancel, onDirtyChange }: AccountFormProps) {
  const [form] = Form.useForm<AccountFormValues>();
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const role = Form.useWatch('role', form);
  // 部門為公司固定清單，只能從下拉選單選擇
  const departments = useQuery({
    queryKey: ['lookup', 'departments'],
    queryFn: lookupApi.departments,
    staleTime: 5 * 60 * 1000,
  });
  const departmentOptions = (departments.data?.items ?? []).map((item) => ({
    value: item.id,
    label: item.name,
  }));

  const handleFinish = async () => {
    setErrorMessage(null);
    const values = form.getFieldsValue(true) as AccountFormValues;
    const input = {
      name: (values.name ?? '').trim(),
      email: (values.email ?? '').trim().toLowerCase(),
      role: values.role,
      department_id: values.role === 'manager' ? (values.department_id ?? null) : null,
    };

    setSubmitting(true);
    try {
      if (mode === 'create') {
        const issued = await accountsApi.create(input);
        onSaved(issued.user, issued.initial_password);
      } else if (initial !== undefined) {
        const updated = await accountsApi.update(initial.id, input);
        onSaved(updated.user, null);
      }
    } catch (error) {
      setErrorMessage(error instanceof ApiError ? error.message : SERVER_BUSY);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card size="small" title={mode === 'create' ? '新增帳號' : `編輯帳號：${initial?.name ?? ''}`} style={{ marginBottom: 16 }}>
      {errorMessage !== null ? (
        <Alert type="error" showIcon message={errorMessage} style={{ marginBottom: 16 }} />
      ) : null}

      <Form<AccountFormValues>
        form={form}
        layout="vertical"
        autoComplete="off"
        initialValues={
          initial !== undefined
            ? {
                name: initial.name,
                email: initial.email,
                role: initial.role,
                department_id: initial.department_id ?? undefined,
              }
            : { role: 'recruiter' }
        }
        onValuesChange={() => onDirtyChange(form.isFieldsTouched())}
        onFinish={handleFinish}
      >
        <Form.Item name="name" label="姓名" rules={[{ required: true, whitespace: true, message: '請輸入姓名' }, { max: 50, message: '姓名最多 50 字' }]}>
          <Input />
        </Form.Item>

        <Form.Item
          name="email"
          label="Email"
          rules={[
            { required: true, whitespace: true, message: '請輸入 Email' },
            {
              validator: (_rule, value: string | undefined) =>
                value === undefined || EMAIL_PATTERN.test(value.trim())
                  ? Promise.resolve()
                  : Promise.reject(new Error('Email 格式不正確')),
            },
          ]}
        >
          <Input type="email" />
        </Form.Item>

        <Form.Item name="role" label="角色" rules={[{ required: true, message: '請選擇角色' }]}>
          <Select options={ROLE_OPTIONS} />
        </Form.Item>

        {role === 'manager' ? (
          <Form.Item name="department_id" label="部門" rules={[{ required: true, message: '用人主管必須選擇部門' }]}>
            <Select
              placeholder="請選擇部門"
              options={departmentOptions}
              loading={departments.isPending}
              notFoundContent={departments.isError ? '無法載入部門清單' : '沒有可選的部門'}
            />
          </Form.Item>
        ) : null}

        <Space>
          <Button type="primary" htmlType="submit" disabled={submitting} loading={submitting}>
            {submitting ? '儲存中…' : '儲存'}
          </Button>
          <Button onClick={onCancel} disabled={submitting}>
            取消
          </Button>
        </Space>
      </Form>
    </Card>
  );
}
