// P07 職缺設定（線框）：Excel 匯入職缺條件、職缺列表、條件明細（唯讀）。
// 職缺本身在人資系統開設，本系統不新增職缺（「新增職缺」停用）。
// 職缺狀態以開關切換開放／關閉（POST /admin/jobs/{id}/open、/close）。
import { useState } from 'react';
import { Button, Drawer, Switch, Table, Tooltip, Typography, message } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { jobsApi, type JobConditionItem, type JobListItem } from '../../../api/jobs';
import { ApiError } from '../../../api/client';
import { AdminTabs } from '../../../features/admin/AdminTabs';
import { ConditionImport } from '../../../features/admin/jobs/ConditionImport';
import { ErrorPanel } from '../../../components/ErrorPanel';
import { PageHeader } from '../../../components/PageHeader';
import { EMPTY_TEXT, formatDate } from '../../../lib/format';

const JOBS_KEY = ['admin', 'jobs'] as const;
const OPEN_GREEN = '#7AC943'; // 職缺狀態開關「開」的顏色

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : '系統忙碌，請稍後再試';
}

function employmentText(job: JobListItem): string {
  return job.employment_type ?? EMPTY_TEXT;
}

function ConditionTable({ items }: { items: JobConditionItem[] }) {
  if (items.length === 0) {
    return <Typography.Text type="secondary">沒有條件</Typography.Text>;
  }
  return (
    <Table<JobConditionItem>
      size="small"
      pagination={false}
      rowKey={(row) => `${row.type}-${row.source_row}`}
      dataSource={items}
      columns={[
        { title: '條件種類', dataIndex: 'kind', width: 120 },
        { title: '條件內容', dataIndex: 'value' },
        { title: 'Excel 原文', dataIndex: 'raw_text' },
      ]}
    />
  );
}

export function AdminJobsPage() {
  const [openId, setOpenId] = useState<number | null>(null);
  const queryClient = useQueryClient();
  const toggleOpen = useMutation({
    mutationFn: ({ id, open }: { id: number; open: boolean }) => (open ? jobsApi.open(id) : jobsApi.close(id)),
    onSuccess: (_, { open }) => {
      void message.success(open ? '職缺已開放' : '職缺已關閉');
      void queryClient.invalidateQueries({ queryKey: JOBS_KEY });
    },
    onError: (error) => void message.error(errorText(error)),
  });
  const query = useQuery({ queryKey: JOBS_KEY, queryFn: jobsApi.list });
  const conditions = useQuery({
    queryKey: [...JOBS_KEY, openId, 'conditions'],
    queryFn: () => jobsApi.conditions(openId as number),
    enabled: openId !== null,
  });
  const jobs = query.data?.items ?? [];
  const openJob = jobs.find((j) => j.id === openId) ?? null;

  return (
    <>
      <PageHeader
        title="職缺設定"
        extra={
          // 停用的按鈕不觸發滑鼠事件，提示要掛在外層 span 上才會出現
          <Tooltip title="請在人資系統開設職缺">
            <span style={{ display: 'inline-block', cursor: 'not-allowed' }}>
              <Button disabled style={{ pointerEvents: 'none' }}>
                新增職缺
              </Button>
            </span>
          </Tooltip>
        }
      />
      <AdminTabs />
      <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 12 }}>
        只有系統管理員可進入
      </Typography.Text>

      <ConditionImport />

      {query.isError ? (
        <ErrorPanel message={errorText(query.error)} onRetry={() => void query.refetch()} />
      ) : (
        <Table<JobListItem>
          rowKey="id"
          loading={query.isPending}
          dataSource={jobs}
          pagination={false}
          columns={[
            { title: '職缺', dataIndex: 'title', width: 200 },
            { title: '類型', key: 'employment', width: 80, render: (_, job) => employmentText(job) },
            { title: '用人量', key: 'headcount', width: 80, render: (_, job) => job.headcount ?? EMPTY_TEXT },
            { title: '部門', dataIndex: 'department', width: 100 },
            { title: '招募負責人', dataIndex: 'recruiter', width: 110 },
            { title: '用人主管', dataIndex: 'hiring_manager', width: 110 },
            {
              title: '必要／加分條件',
              key: 'conditions',
              width: 130,
              render: (_, job) => (
                <Button type="link" size="small" style={{ padding: 0 }} onClick={() => setOpenId(job.id)}>
                  {job.required_count} ／ {job.preferred_count}
                </Button>
              ),
            },
            { title: '開缺日', key: 'opened', width: 110, render: (_, job) => (job.opened_at ? formatDate(job.opened_at) : EMPTY_TEXT) },
            {
              title: '職缺狀態',
              key: 'status',
              width: 90,
              render: (_, job) => (
                <Switch
                  checked={job.is_open}
                  checkedChildren="開"
                  unCheckedChildren="關"
                  style={job.is_open ? { backgroundColor: OPEN_GREEN } : undefined}
                  aria-label={`${job.title}：${job.is_open ? '開' : '關'}`}
                  loading={toggleOpen.isPending && toggleOpen.variables?.id === job.id}
                  onChange={(open) => toggleOpen.mutate({ id: job.id, open })}
                />
              ),
            },
          ]}
        />
      )}

      <Drawer
        title={openJob === null ? '' : `職缺條件明細（唯讀）：${openJob.title}`}
        open={openId !== null}
        onClose={() => setOpenId(null)}
        width={640}
        destroyOnHidden
      >
        {conditions.isPending ? (
          <Typography.Text type="secondary">載入中…</Typography.Text>
        ) : conditions.isError ? (
          <ErrorPanel message={errorText(conditions.error)} onRetry={() => void conditions.refetch()} />
        ) : (
          <>
            <Typography.Title level={5}>必要條件（{conditions.data.required.length}）</Typography.Title>
            <ConditionTable items={conditions.data.required} />
            <Typography.Title level={5} style={{ marginTop: 24 }}>
              加分條件（{conditions.data.preferred.length}）
            </Typography.Title>
            <ConditionTable items={conditions.data.preferred} />
            <Typography.Text type="secondary" style={{ display: 'block', marginTop: 16 }}>
              唯讀。修改條件請重新匯入 Excel；舊的條件會保留為停用，不會刪除。
            </Typography.Text>
          </>
        )}
      </Drawer>
    </>
  );
}
