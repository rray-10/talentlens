// P07 職缺與負責人（前端 欣芮）。只有系統管理員可進入；與 P06 共用「權限管理」標題與分頁。
import { useState } from 'react';
import { Button, message, Space, Table, Tag } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { jobsApi, type JobDetail, type JobListItem } from '../../../api/jobs';
import { ApiError } from '../../../api/client';
import { AdminTabs } from '../../../features/admin/AdminTabs';
import { JobForm } from '../../../features/admin/jobs/JobForm';
import { ConfirmDialog } from '../../../components/ConfirmDialog';
import { ErrorPanel } from '../../../components/ErrorPanel';
import { PageHeader } from '../../../components/PageHeader';

const JOBS_KEY = ['admin', 'jobs'] as const;
const SERVER_BUSY = '系統忙碌，請稍後再試';

type EditState = { mode: 'create' } | { mode: 'edit'; job: JobDetail } | null;

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : SERVER_BUSY;
}

export function AdminJobsPage() {
  const queryClient = useQueryClient();

  const [editing, setEditing] = useState<EditState>(null);
  const [dirty, setDirty] = useState(false);
  const [pendingEdit, setPendingEdit] = useState<EditState | null>(null);
  const [confirmClose, setConfirmClose] = useState<JobListItem | null>(null);

  const query = useQuery({ queryKey: JOBS_KEY, queryFn: jobsApi.list });
  const jobs = query.data?.items ?? [];

  const refresh = () => queryClient.invalidateQueries({ queryKey: JOBS_KEY });

  const toggleMutation = useMutation({
    mutationFn: (vars: { job: JobListItem; open: boolean }) =>
      vars.open ? jobsApi.open(vars.job.id) : jobsApi.close(vars.job.id),
    onSuccess: (_result, vars) => {
      void refresh();
      message.success(`已${vars.open ? '開啟' : '關閉'}「${vars.job.title}」`);
    },
    onError: (error) => message.error(errorText(error)),
  });

  /** 有未儲存修改時，先確認再切換到另一份表單 */
  const requestEdit = (next: EditState) => {
    if (dirty) {
      setPendingEdit(next);
      return;
    }
    setEditing(next);
    setDirty(false);
  };

  const openEdit = async (job: JobListItem) => {
    try {
      const detail = await jobsApi.get(job.id);
      requestEdit({ mode: 'edit', job: detail.job });
    } catch (error) {
      message.error(errorText(error));
    }
  };

  const handleSaved = (rematched: number) => {
    void refresh();
    setEditing(null);
    setDirty(false);
    if (rematched > 0) {
      message.success(`已儲存，並自動歸入 ${rematched} 筆待指派履歷`);
    } else {
      message.success('已儲存');
    }
  };

  const columns: ColumnsType<JobListItem> = [
    { title: '職缺名稱', dataIndex: 'title', key: 'title' },
    {
      title: '部門／組別',
      key: 'org',
      render: (_value, job) => (job.team !== null ? `${job.department}／${job.team}` : job.department),
    },
    { title: '負責招募', dataIndex: 'recruiter', key: 'recruiter' },
    { title: '用人主管', dataIndex: 'hiring_manager', key: 'hiring_manager' },
    {
      title: '平台名稱對照',
      dataIndex: 'alias_count',
      key: 'alias_count',
      render: (count: number) => `${count} 筆`,
    },
    {
      title: '狀態',
      key: 'status',
      render: (_value, job) => (job.is_open ? <Tag color="success">開放</Tag> : <Tag>關閉</Tag>),
    },
    {
      title: '操作',
      key: 'actions',
      render: (_value, job) => (
        <Space size={4}>
          <Button type="link" size="small" onClick={() => void openEdit(job)}>
            編輯
          </Button>
          {job.is_open ? (
            <Button type="link" size="small" danger onClick={() => setConfirmClose(job)}>
              關閉
            </Button>
          ) : (
            <Button type="link" size="small" onClick={() => toggleMutation.mutate({ job, open: true })}>
              開啟
            </Button>
          )}
        </Space>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title="權限管理"
        extra={
          <Button type="primary" disabled={query.isError} onClick={() => requestEdit({ mode: 'create' })}>
            新增職缺
          </Button>
        }
      />

      <AdminTabs dirty={dirty} />

      {editing !== null ? (
        <JobForm
          key={editing.mode === 'create' ? 'create' : `edit-${editing.job.id}`}
          mode={editing.mode}
          initial={editing.mode === 'edit' ? editing.job : undefined}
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
        <Table<JobListItem>
          rowKey="id"
          columns={columns}
          dataSource={jobs}
          loading={query.isPending}
          pagination={false}
          scroll={{ x: 'max-content' }}
          locale={{ emptyText: '尚無職缺' }}
        />
      )}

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
        open={confirmClose !== null}
        title={`關閉「${confirmClose?.title ?? ''}」？`}
        content="關閉不會刪除已歸入的履歷，負責人仍看得到。新來信仍可歸入此職缺。"
        confirmText="關閉"
        danger
        onConfirm={() => {
          if (confirmClose !== null) {
            toggleMutation.mutate({ job: confirmClose, open: false });
          }
          setConfirmClose(null);
        }}
        onCancel={() => setConfirmClose(null)}
      />
    </>
  );
}
