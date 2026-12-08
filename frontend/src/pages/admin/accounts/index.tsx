// P06 帳號管理（前端 欣芮）。只有系統管理員可進入；列表不分頁，新增與編輯共用展開的表單。
import { useState } from 'react';
import { Button, message, Space, Table, Tag, Typography } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { accountsApi, type Account } from '../../../api/accounts';
import { ApiError } from '../../../api/client';
import { ROLE_LABELS } from '../../../auth/roles';
import { useAuth } from '../../../auth/useAuth';
import { AdminTabs } from '../../../features/admin/AdminTabs';
import { AccountForm } from '../../../features/admin/accounts/AccountForm';
import { PasswordIssuedModal } from '../../../features/admin/accounts/PasswordIssuedModal';
import { ConfirmDialog } from '../../../components/ConfirmDialog';
import { ErrorPanel } from '../../../components/ErrorPanel';
import { PageHeader } from '../../../components/PageHeader';
import { EMPTY_TEXT, formatTaipeiText } from '../../../lib/format';

const ACCOUNTS_KEY = ['admin', 'accounts'] as const;
const SERVER_BUSY = '系統忙碌，請稍後再試';

type EditState = { mode: 'create' } | { mode: 'edit'; account: Account } | null;

type ConfirmState =
  | { kind: 'disable' | 'enable' | 'reset' | 'unlock'; account: Account }
  | null;

interface IssuedState {
  title: string;
  email: string;
  password: string;
}

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : SERVER_BUSY;
}

export function AdminAccountsPage() {
  const queryClient = useQueryClient();
  const { user: currentUser } = useAuth();
  const currentUserId = Number(currentUser.id);

  const [editing, setEditing] = useState<EditState>(null);
  const [dirty, setDirty] = useState(false);
  const [pendingEdit, setPendingEdit] = useState<EditState | null>(null);
  const [confirm, setConfirm] = useState<ConfirmState>(null);
  const [issued, setIssued] = useState<IssuedState | null>(null);

  const query = useQuery({
    queryKey: ACCOUNTS_KEY,
    queryFn: accountsApi.list,
  });
  const accounts = query.data?.items ?? [];

  const refresh = () => queryClient.invalidateQueries({ queryKey: ACCOUNTS_KEY });

  const toggleMutation = useMutation({
    mutationFn: (vars: { account: Account; active: boolean }) =>
      vars.active ? accountsApi.enable(vars.account.id) : accountsApi.disable(vars.account.id),
    onSuccess: (_result, vars) => {
      void refresh();
      message.success(`已${vars.active ? '啟用' : '停用'}「${vars.account.name}」`);
    },
    onError: (error) => message.error(errorText(error)),
  });

  const resetMutation = useMutation({
    mutationFn: (account: Account) => accountsApi.resetPassword(account.id),
    onSuccess: (result) => {
      void refresh();
      setIssued({ title: '已重設密碼', email: result.user.email, password: result.initial_password });
    },
    onError: (error) => message.error(errorText(error)),
  });

  const unlockMutation = useMutation({
    mutationFn: (account: Account) => accountsApi.unlock(account.id),
    onSuccess: (_result, account) => {
      void refresh();
      message.success(`已解除「${account.name}」的鎖定`);
    },
    onError: (error) => message.error(errorText(error)),
  });

  /** 表單有未儲存內容時，先確認再切換到另一份表單 */
  const requestEdit = (next: EditState) => {
    if (dirty) {
      setPendingEdit(next);
      return;
    }
    setEditing(next);
    setDirty(false);
  };

  const handleSaved = (account: Account, initialPassword: string | null) => {
    void refresh();
    setEditing(null);
    setDirty(false);
    if (initialPassword !== null) {
      setIssued({ title: '帳號已建立', email: account.email, password: initialPassword });
    } else {
      message.success('已儲存');
    }
  };

  const runConfirm = () => {
    if (confirm === null) {
      return;
    }
    const { kind, account } = confirm;
    setConfirm(null);
    if (kind === 'disable') {
      toggleMutation.mutate({ account, active: false });
    } else if (kind === 'enable') {
      toggleMutation.mutate({ account, active: true });
    } else if (kind === 'reset') {
      resetMutation.mutate(account);
    } else {
      unlockMutation.mutate(account);
    }
  };

  const confirmProps = (() => {
    if (confirm === null) {
      return null;
    }
    const name = confirm.account.name;
    switch (confirm.kind) {
      case 'disable':
        return {
          title: `停用「${name}」？`,
          content: '停用後該帳號無法登入，目前登入中的工作階段會立即失效。可以隨時重新啟用。',
          confirmText: '停用',
          danger: true,
        };
      case 'enable':
        return { title: `啟用「${name}」？`, content: '啟用後該帳號可以重新登入。', confirmText: '啟用', danger: false };
      case 'reset':
        return {
          title: `重設「${name}」的密碼？`,
          content: '系統會產生新的隨機密碼，舊密碼立即失效，並登出該帳號所有登入中的工作階段。',
          confirmText: '重設密碼',
          danger: true,
        };
      case 'unlock':
        return {
          title: `解除「${name}」的鎖定？`,
          content: '解除後該帳號可以立即嘗試登入。',
          confirmText: '解除鎖定',
          danger: false,
        };
    }
  })();

  const columns: ColumnsType<Account> = [
    { title: '姓名', dataIndex: 'name', key: 'name' },
    { title: 'Email', dataIndex: 'email', key: 'email' },
    {
      title: '角色',
      dataIndex: 'role',
      key: 'role',
      render: (role: Account['role']) => ROLE_LABELS[role],
    },
    {
      title: '部門',
      dataIndex: 'department',
      key: 'department',
      render: (department: string | null) => department ?? EMPTY_TEXT,
    },
    {
      title: '狀態',
      key: 'status',
      render: (_value, account) => (
        <Space size={4}>
          {account.is_active ? <Tag color="success">啟用</Tag> : <Tag>停用</Tag>}
          {account.is_locked ? <Tag color="error">已鎖定</Tag> : null}
        </Space>
      ),
    },
    {
      title: '最後登入時間',
      dataIndex: 'last_login_at',
      key: 'last_login_at',
      render: (value: string | null) => formatTaipeiText(value),
    },
    {
      title: '操作',
      key: 'actions',
      render: (_value, account) => {
        const isSelf = account.id === currentUserId;
        return (
          <Space size={4} wrap>
            <Button type="link" size="small" onClick={() => requestEdit({ mode: 'edit', account })}>
              編輯
            </Button>
            {account.is_active ? (
              <Button
                type="link"
                size="small"
                danger
                disabled={isSelf}
                title={isSelf ? '不能停用自己的帳號' : undefined}
                onClick={() => setConfirm({ kind: 'disable', account })}
              >
                停用
              </Button>
            ) : (
              <Button type="link" size="small" onClick={() => setConfirm({ kind: 'enable', account })}>
                啟用
              </Button>
            )}
            <Button type="link" size="small" onClick={() => setConfirm({ kind: 'reset', account })}>
              重設密碼
            </Button>
            {account.is_locked ? (
              <Button type="link" size="small" onClick={() => setConfirm({ kind: 'unlock', account })}>
                解除鎖定
              </Button>
            ) : null}
          </Space>
        );
      },
    },
  ];

  return (
    <>
      <PageHeader
        title="權限管理"
        extra={
          <Button
            type="primary"
            disabled={query.isError}
            onClick={() => requestEdit({ mode: 'create' })}
          >
            新增帳號
          </Button>
        }
      />

      <AdminTabs dirty={dirty} />

      {editing !== null ? (
        <AccountForm
          key={editing.mode === 'create' ? 'create' : `edit-${editing.account.id}`}
          mode={editing.mode}
          initial={editing.mode === 'edit' ? editing.account : undefined}
          onSaved={handleSaved}
          onCancel={() => {
            setEditing(null);
            setDirty(false);
          }}
          onDirtyChange={setDirty}
        />
      ) : null}

      {query.isError ? (
        <ErrorPanel message={errorText(query.error)} onRetry={() => void query.refetch()} />
      ) : (
        <Table<Account>
          rowKey="id"
          columns={columns}
          dataSource={accounts}
          loading={query.isPending}
          pagination={false}
          scroll={{ x: 'max-content' }}
          locale={{ emptyText: '尚無帳號' }}
        />
      )}

      <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>
        帳號不提供刪除，只能停用。停用與重設密碼會立即登出該帳號。
      </Typography.Paragraph>

      <ConfirmDialog
        open={pendingEdit !== null}
        title="放棄未儲存的修改？"
        content="切換到另一筆資料後，目前表單中尚未儲存的內容會遺失。"
        confirmText="放棄修改"
        danger
        onConfirm={() => {
          if (pendingEdit !== null) {
            setEditing(pendingEdit);
          }
          setPendingEdit(null);
          setDirty(false);
        }}
        onCancel={() => setPendingEdit(null)}
      />

      <ConfirmDialog
        open={confirm !== null}
        title={confirmProps?.title ?? ''}
        content={confirmProps?.content}
        confirmText={confirmProps?.confirmText ?? '確認'}
        danger={confirmProps?.danger ?? false}
        onConfirm={runConfirm}
        onCancel={() => setConfirm(null)}
      />

      <PasswordIssuedModal
        open={issued !== null}
        title={issued?.title ?? ''}
        email={issued?.email ?? ''}
        password={issued?.password ?? ''}
        onClose={() => setIssued(null)}
      />
    </>
  );
}
