// P03 履歷列表：條件全部存在網址上，任一條件變更都重新查詢
import { useEffect, useRef, useState } from 'react';
import { Button, Checkbox, Segmented, Typography, message } from 'antd';
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocation } from 'react-router-dom';
import { fetchJobOptions, fetchResumeList } from '../../api/resumes';
import { useCurrentUser } from '../../auth/useCurrentUser';
import { EmptyState } from '../../components/EmptyState';
import { ErrorPanel } from '../../components/ErrorPanel';
import { PageHeader } from '../../components/PageHeader';
import { ExportExcelButton, ImportEmailsButton, SyncEmailsButton } from '../../features/resumes/ActionSlots';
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
import { useQueryState } from '../../lib/query-state';

/** 「成功 N 筆」；部分失敗時列出失敗筆數與原因（同樣原因合併計數） */
export function ResumesPage() {
  const { search } = useLocation();
  const { values, setValue, setValues, clearFilters } = useQueryState(RESUME_LIST_QUERY);
  const params = toListParams(values);
  const tableTopRef = useRef<HTMLDivElement>(null);
  const queryClient = useQueryClient();
  const [, messageHolder] = message.useMessage();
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
                <SyncEmailsButton onDone={reloadList} />
                <ExportExcelButton params={params} disabled={data === undefined || total === 0} />
                <ImportEmailsButton onDone={reloadList} />
              </>
            ) : null}
          </>
        }
      />
      <div style={{ marginBottom: 12, maxWidth: 480 }}>
        <ResumeSearchBar value={values.q} onSearch={(q) => setValues({ q })} />
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 12 }}>
      <Segmented<string>
        value={values.match_result ?? 'all'}
        onChange={(value) => setValues({ match_result: value === 'all' ? null : (value as never), page: 1 })}
        options={[
          { value: 'all', label: '全部' },
          { value: '符合', label: '符合' },
          { value: '待確認', label: '待確認' },
          { value: '不符合', label: '不符合' },
          { value: 'referrable', label: '可轉介' },
        ]}
      />
      <Checkbox
        checked={values.include_closed}
        onChange={(e) => setValues({ include_closed: e.target.checked, page: 1 })}
      >
        包含已結案
      </Checkbox>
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
          <BatchActionBar selected={selectedItems} />
        ) : null}
        {content}
      </div>
    </>
  );
}
