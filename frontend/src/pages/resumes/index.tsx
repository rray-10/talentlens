// P03 履歷列表：條件全部存在網址上，任一條件變更都重新查詢
import { useEffect, useRef, useState } from 'react';
import { Button, Typography, message } from 'antd';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocation } from 'react-router-dom';
import { fetchJobOptions, fetchResumeList, type BatchStatusResponse } from '../../api/resumes';
import { useCurrentUser } from '../../auth/useCurrentUser';
import { EmptyState } from '../../components/EmptyState';
import { ErrorPanel } from '../../components/ErrorPanel';
import { PageHeader } from '../../components/PageHeader';
import { ImportEmailsButton, WeiPendingButton } from '../../features/resumes/ActionSlots';
import { BatchActionBar } from '../../features/resumes/BatchActionBar';
import { canEditResumes } from '../../features/resumes/permissions';
import { ResumeFilterBar } from '../../features/resumes/ResumeFilterBar';
import { ResumeSearchBar } from '../../features/resumes/ResumeSearchBar';
import { ResumeTable } from '../../features/resumes/ResumeTable';
import {
  DEFAULT_ORDER,
  DEFAULT_SORT,
  RESUME_LIST_QUERY,
  hasActiveFilters,
  toListParams,
} from '../../features/resumes/listQuery';
import type { ResumeStatus } from '../../lib/constants';
import { useQueryState } from '../../lib/query-state';

/** 「成功 N 筆」；部分失敗時列出失敗筆數與原因（同樣原因合併計數） */
function batchResultText(result: BatchStatusResponse, status: ResumeStatus): string {
  const success = `已將 ${result.succeeded.length} 筆變更為「${status}」`;
  if (result.failed.length === 0) {
    return success;
  }
  const reasons = new Map<string, number>();
  for (const item of result.failed) {
    reasons.set(item.message, (reasons.get(item.message) ?? 0) + 1);
  }
  const detail = [...reasons].map(([reason, count]) => `${reason}（${count} 筆）`).join('、');
  const failure = `失敗 ${result.failed.length} 筆：${detail}`;
  return result.succeeded.length === 0 ? `變更失敗。${failure}` : `${success}；${failure}`;
}

export function ResumesPage() {
  const { search } = useLocation();
  const { values, setValue, setValues, clearFilters } = useQueryState(RESUME_LIST_QUERY);
  const params = toListParams(values);
  const tableTopRef = useRef<HTMLDivElement>(null);
  const queryClient = useQueryClient();
  const [messageApi, messageHolder] = message.useMessage();
  const { user } = useCurrentUser();
  const editable = canEditResumes(user.role);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);

  const { data, isPending, isFetching, isError, error, refetch } = useQuery({
    queryKey: ['resumes', 'list', params],
    queryFn: () => fetchResumeList(params),
    placeholderData: keepPreviousData,
  });

  const jobOptions = useQuery({
    queryKey: ['resumes', 'job-options'],
    queryFn: fetchJobOptions,
  });

  // 網址頁碼超出範圍時，後端回最後一頁；把網址改成實際頁碼
  useEffect(() => {
    if (data !== undefined && data.page !== values.page) {
      setValue('page', data.page);
    }
  }, [data, values.page, setValue]);

  // 換頁、改條件後清除勾選（只支援同一頁內批次）
  const paramsKey = JSON.stringify(params);
  useEffect(() => {
    setSelectedIds([]);
  }, [paramsKey]);

  const reloadList = () => {
    setSelectedIds([]);
    void queryClient.invalidateQueries({ queryKey: ['resumes', 'list'] });
  };

  const selectedItems = (data?.items ?? []).filter((item) => selectedIds.includes(item.id));

  const filtered = hasActiveFilters(values);
  const total = data?.total ?? 0;

  let content;
  if (isError) {
    content = <ErrorPanel message={error.message} onRetry={() => void refetch()} />;
  } else if (data !== undefined && data.total === 0) {
    content = (
      <EmptyState
        description="沒有符合條件的履歷"
        action={filtered ? <Button onClick={clearFilters}>清除篩選</Button> : undefined}
      />
    );
  } else {
    content = (
      <ResumeTable
        items={data?.items ?? []}
        loading={isPending || isFetching}
        search={search}
        selection={editable ? { selectedIds, onChange: setSelectedIds } : undefined}
        sortField={values.sort ?? DEFAULT_SORT}
        sortOrder={values.order ?? DEFAULT_ORDER}
        onSortChange={(sort, order) => {
          const isDefault = sort === DEFAULT_SORT && order === DEFAULT_ORDER;
          setValues({ sort: isDefault ? null : sort, order: isDefault ? null : order, page: 1 });
        }}
        pagination={{
          total,
          page: data?.page ?? values.page,
          pageSize: data?.page_size ?? 20,
          onChange: (page) => {
            setValue('page', page);
            tableTopRef.current?.scrollIntoView({ block: 'start' });
          },
        }}
      />
    );
  }

  return (
    <>
      {messageHolder}
      <PageHeader
        title="履歷"
        extra={
          <>
            {data !== undefined ? <Typography.Text type="secondary">共 {total} 筆</Typography.Text> : null}
            {editable ? (
              <>
                <WeiPendingButton label="同步信件" />
                <WeiPendingButton label="匯出 Excel" />
                <ImportEmailsButton onDone={reloadList} />
              </>
            ) : null}
          </>
        }
      />
      <div style={{ marginBottom: 12, maxWidth: 480 }}>
        <ResumeSearchBar value={values.q} onSearch={(q) => setValues({ q })} />
      </div>
      <ResumeFilterBar
        values={values}
        setValues={setValues}
        clearFilters={clearFilters}
        jobOptions={jobOptions.data?.items ?? []}
        jobOptionsLoading={jobOptions.isPending}
      />
      <div ref={tableTopRef}>
        {editable && selectedItems.length > 0 ? (
          <BatchActionBar
            selected={selectedItems}
            onStatusChanged={(result, status) => {
              const text = batchResultText(result, status);
              if (result.failed.length === 0) {
                void messageApi.success(text);
              } else if (result.succeeded.length === 0) {
                void messageApi.error(text, 8);
              } else {
                void messageApi.warning(text, 8);
              }
              reloadList();
            }}
            onStatusError={(text) => void messageApi.error(text)}
            onArchived={(count) => {
              void messageApi.success(`已封存 ${count} 筆`);
              reloadList();
            }}
          />
        ) : null}
        {content}
      </div>
    </>
  );
}
