// P03 履歷列表：條件全部存在網址上，任一條件變更都重新查詢
import { useEffect, useRef } from 'react';
import { Button, Typography } from 'antd';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useLocation } from 'react-router-dom';
import { fetchJobOptions, fetchResumeList } from '../../api/resumes';
import { EmptyState } from '../../components/EmptyState';
import { ErrorPanel } from '../../components/ErrorPanel';
import { PageHeader } from '../../components/PageHeader';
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
import { useQueryState } from '../../lib/query-state';

export function ResumesPage() {
  const { search } = useLocation();
  const { values, setValue, setValues, clearFilters } = useQueryState(RESUME_LIST_QUERY);
  const params = toListParams(values);
  const tableTopRef = useRef<HTMLDivElement>(null);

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
      <PageHeader
        title="履歷"
        extra={data !== undefined ? <Typography.Text type="secondary">共 {total} 筆</Typography.Text> : null}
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
      <div ref={tableTopRef}>{content}</div>
    </>
  );
}
