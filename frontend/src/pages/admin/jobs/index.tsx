// P07 職缺設定（線框）：Excel 匯入職缺條件、職缺列表、條件明細（唯讀）。
// 職缺本身在人資系統開設，本系統不新增職缺（「新增職缺」停用）。
import { useState } from 'react';
import { Button, Drawer, Table, Tag, Typography } from 'antd';
import { useQuery } from '@tanstack/react-query';
import { jobsApi, type JobConditionItem, type JobListItem } from '../../../api/jobs';
import { ApiError } from '../../../api/client';
import { AdminTabs } from '../../../features/admin/AdminTabs';
import { ConditionImport } from '../../../features/admin/jobs/ConditionImport';
import { ErrorPanel } from '../../../components/ErrorPanel';
import { PageHeader } from '../../../components/PageHeader';
import { EMPTY_TEXT, formatDate } from '../../../lib/format';

const JOBS_KEY = ['admin', 'jobs'] as const;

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
        { title: '列號', dataIndex: 'source_row', width: 70 },
      ]}
    />
  );
}

export function AdminJobsPage() {
  const [openId, setOpenId] = useState<number | null>(null);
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
          <Button disabled title="請在人資系統開設職缺">
            新增職缺
          </Button>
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
              title: '狀態',
              key: 'status',
              width: 80,
              render: (_, job) => (job.is_open ? <Tag color="green">開放</Tag> : <Tag>關閉</Tag>),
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
