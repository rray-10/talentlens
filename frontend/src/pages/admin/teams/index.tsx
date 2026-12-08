// 組別管理（前端 欣芮）。只有系統管理員可進入；組別屬於部門，停用後不能再指派給新職缺或主管。
import { useState } from 'react';
import { Alert, Button, Card, Form, Input, Select, Space, Table, Tag, message } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { teamsApi, type TeamItem } from '../../../api/teams';
import { ApiError } from '../../../api/client';
import { lookupApi } from '../../../api/lookup';
import { AdminTabs } from '../../../features/admin/AdminTabs';
import { ConfirmDialog } from '../../../components/ConfirmDialog';
import { ErrorPanel } from '../../../components/ErrorPanel';
import { PageHeader } from '../../../components/PageHeader';

const TEAMS_KEY = ['admin', 'teams'] as const;
const SERVER_BUSY = '系統忙碌，請稍後再試';

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : SERVER_BUSY;
}

interface TeamFormValues {
  name: string;
  department_id?: number;
}

type EditState = { mode: 'create' } | { mode: 'edit'; team: TeamItem } | null;

export function AdminTeamsPage() {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<EditState>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [confirmDisable, setConfirmDisable] = useState<TeamItem | null>(null);
  const [form] = Form.useForm<TeamFormValues>();

  const query = useQuery({ queryKey: TEAMS_KEY, queryFn: teamsApi.list });
  const departments = useQuery({ queryKey: ['lookup', 'departments'], queryFn: lookupApi.departments, staleTime: 300_000 });
  const refresh = () => queryClient.invalidateQueries({ queryKey: TEAMS_KEY });

  const toggleMutation = useMutation({
    mutationFn: (vars: { team: TeamItem; active: boolean }) =>
      vars.active ? teamsApi.enable(vars.team.id) : teamsApi.disable(vars.team.id),
    onSuccess: (_result, vars) => {
      void refresh();
      message.success(`已${vars.active ? '啟用' : '停用'}「${vars.team.name}」`);
    },
    onError: (error) => message.error(errorText(error)),
  });

  const openForm = (next: EditState) => {
    setEditing(next);
    setFormError(null);
    if (next === null) {
      return;
    }
    if (next.mode === 'edit') {
      form.setFieldsValue({ name: next.team.name, department_id: next.team.department_id });
    } else {
      form.resetFields();
    }
  };

  const handleSave = async () => {
    setFormError(null);
    const values = form.getFieldsValue(true) as TeamFormValues;
    const name = (values.name ?? '').trim();
    setSubmitting(true);
    try {
      if (editing?.mode === 'edit') {
        const changes: { name?: string; department_id?: number | null } = { name };
        if (values.department_id !== editing.team.department_id) {
          changes.department_id = values.department_id ?? null;
        }
        await teamsApi.update(editing.team.id, changes);
        message.success('已儲存');
      } else {
        await teamsApi.create({ name, department_id: values.department_id ?? null });
        message.success('已新增組別');
      }
      void refresh();
      openForm(null);
    } catch (error) {
      setFormError(errorText(error));
    } finally {
      setSubmitting(false);
    }
  };

  const columns: ColumnsType<TeamItem> = [
    { title: '組別', dataIndex: 'name', key: 'name' },
    { title: '部門', dataIndex: 'department', key: 'department' },
    { title: '職缺數', dataIndex: 'job_count', key: 'job_count' },
    { title: '主管數', dataIndex: 'member_count', key: 'member_count' },
    {
      title: '狀態',
      key: 'status',
      render: (_value, team) => (team.is_active ? <Tag color="success">啟用</Tag> : <Tag>停用</Tag>),
    },
    {
      title: '操作',
      key: 'actions',
      render: (_value, team) => (
        <Space size={4}>
          <Button type="link" size="small" onClick={() => openForm({ mode: 'edit', team })}>
            編輯
          </Button>
          {team.is_active ? (
            <Button type="link" size="small" danger onClick={() => setConfirmDisable(team)}>
              停用
            </Button>
          ) : (
            <Button type="link" size="small" onClick={() => toggleMutation.mutate({ team, active: true })}>
              啟用
            </Button>
          )}
        </Space>
      ),
    },
  ];

  const inUse = editing?.mode === 'edit' && (editing.team.job_count > 0 || editing.team.member_count > 0);

  return (
    <>
      <PageHeader
        title="權限管理"
        extra={
          <Button type="primary" disabled={query.isError} onClick={() => openForm({ mode: 'create' })}>
            新增組別
          </Button>
        }
      />
      <AdminTabs />

      {editing !== null ? (
        <Card size="small" title={editing.mode === 'create' ? '新增組別' : `編輯組別：${editing.team.name}`} style={{ marginBottom: 16 }}>
          {formError !== null ? <Alert type="error" showIcon message={formError} style={{ marginBottom: 16 }} /> : null}
          {inUse ? (
            <Alert type="info" showIcon message="此組別已有職缺或主管，不能更換部門。" style={{ marginBottom: 16 }} />
          ) : null}
          <Form form={form} layout="vertical" autoComplete="off" onFinish={() => void handleSave()}>
            <Form.Item name="name" label="組別名稱" rules={[{ required: true, whitespace: true, message: '請輸入組別名稱' }, { max: 50, message: '最多 50 字' }]}>
              <Input />
            </Form.Item>
            <Form.Item name="department_id" label="所屬部門" rules={[{ required: true, message: '請選擇部門' }]}>
              <Select
                disabled={inUse}
                loading={departments.isPending}
                options={(departments.data?.items ?? []).map((d) => ({ value: d.id, label: d.name }))}
              />
            </Form.Item>
            <Space>
              <Button type="primary" htmlType="submit" disabled={submitting} loading={submitting}>
                儲存
              </Button>
              <Button onClick={() => openForm(null)} disabled={submitting}>
                取消
              </Button>
            </Space>
          </Form>
        </Card>
      ) : null}

      {query.isError ? (
        <ErrorPanel message={errorText(query.error)} onRetry={() => void query.refetch()} />
      ) : (
        <Table<TeamItem>
          rowKey="id"
          columns={columns}
          dataSource={query.data?.items ?? []}
          loading={query.isPending}
          pagination={false}
          scroll={{ x: 'max-content' }}
          locale={{ emptyText: '尚未建立組別。公司沒有組別時可以不建立。' }}
        />
      )}

      <ConfirmDialog
        open={confirmDisable !== null}
        title={`停用「${confirmDisable?.name ?? ''}」？`}
        content="停用後不能再指派給新職缺或主管；既有的職缺與主管仍保留此組別。"
        confirmText="停用"
        danger
        onConfirm={() => {
          if (confirmDisable !== null) {
            toggleMutation.mutate({ team: confirmDisable, active: false });
          }
          setConfirmDisable(null);
        }}
        onCancel={() => setConfirmDisable(null)}
      />
    </>
  );
}
