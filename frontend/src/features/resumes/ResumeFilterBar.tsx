// P03 篩選列：應徵職缺、來源管道、配對結果、流程狀態（皆可多選）、投遞日期，以及清除篩選。
// 首頁帶入的「解析失敗」以隱藏條件呈現（可用 × 移除）。標籤名稱與列表表頭一致。
import { useEffect, useState, type ReactNode } from 'react';
import { Button, DatePicker, Popover, Select, Space, Tag, Typography } from 'antd';
import { Info } from 'lucide-react';
import dayjs, { type Dayjs } from 'dayjs';
import {
  FLOW_STATUS_OPTIONS,
  MATCH_FILTER_OPTIONS,
  type FlowStatus,
  type JobOption,
  type MatchFilter,
} from '../../api/resumes';
import { SOURCE_CHANNELS, type SourceChannel } from '../../lib/constants';
import type { QueryPatch } from '../../lib/query-state';
import { hasActiveFilters, type RESUME_LIST_QUERY, type ResumeListQuery } from './listQuery';

const UNCLASSIFIED = 'unclassified';

export interface ResumeFilterBarProps {
  values: ResumeListQuery;
  setValues: (patch: QueryPatch<typeof RESUME_LIST_QUERY>) => void;
  clearFilters: () => void;
  jobOptions: JobOption[];
  jobOptionsLoading?: boolean;
}

function toDayjs(value: string | null): Dayjs | null {
  return value === null ? null : dayjs(value);
}

function dateError(from: string | null, to: string | null): string | null {
  return from !== null && to !== null && to < from ? '迄日不可早於起日' : null;
}

function FilterItem({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <Space size={8}>
      <Typography.Text>{label}</Typography.Text>
      {children}
    </Space>
  );
}

const DATE_TIP = (
  <div style={{ maxWidth: 260 }}>
    <div>預設只顯示近三個月的投遞。</div>
    <div>要看更早的投遞，請選擇投遞日期範圍。</div>
    <div style={{ marginTop: 6, color: '#8c8c8c' }}>投遞日期：有投遞時間者為投遞時間，否則為收信時間。</div>
  </div>
);

export function ResumeFilterBar({
  values,
  setValues,
  clearFilters,
  jobOptions,
  jobOptionsLoading = false,
}: ResumeFilterBarProps) {
  // 日期先存在畫面上，驗證通過才寫進網址（不合法時顯示錯誤、不查詢）
  const [dateFrom, setDateFrom] = useState(values.received_from);
  const [dateTo, setDateTo] = useState(values.received_to);

  // 網址被外部改變（清除篩選、首頁帶入、上一頁）時同步
  useEffect(() => {
    setDateFrom(values.received_from);
    setDateTo(values.received_to);
  }, [values.received_from, values.received_to]);

  const dateMessage = dateError(dateFrom, dateTo);

  const changeDates = (from: string | null, to: string | null) => {
    setDateFrom(from);
    setDateTo(to);
    if (dateError(from, to) === null) {
      setValues({ received_from: from, received_to: to });
    }
  };

  const showClear = hasActiveFilters(values) || dateMessage !== null;

  const handleClear = () => {
    setDateFrom(null);
    setDateTo(null);
    clearFilters();
  };

  const jobSelectOptions = jobOptions.map((job) => ({
    value: job.id === null ? UNCLASSIFIED : String(job.id),
    label: job.title,
  }));

  return (
    <div style={{ marginBottom: 16 }}>
      <Space wrap size={[16, 8]} align="center">
        <FilterItem label="應徵職缺">
          <Select<string[]>
            mode="multiple"
            allowClear
            placeholder="全部"
            style={{ minWidth: 200 }}
            maxTagCount="responsive"
            value={values.job}
            loading={jobOptionsLoading}
            options={jobSelectOptions}
            onChange={(job: string[]) => setValues({ job })}
            aria-label="應徵職缺"
          />
        </FilterItem>
        <FilterItem label="來源管道">
          <Select<SourceChannel[]>
            mode="multiple"
            allowClear
            placeholder="全部"
            style={{ minWidth: 180 }}
            maxTagCount="responsive"
            value={values.source}
            options={SOURCE_CHANNELS.map((source) => ({ value: source, label: source }))}
            onChange={(source: SourceChannel[]) => setValues({ source })}
            aria-label="來源管道"
          />
        </FilterItem>
        <FilterItem label="配對結果">
          <Select<MatchFilter[]>
            mode="multiple"
            allowClear
            placeholder="全部"
            style={{ minWidth: 160 }}
            maxTagCount="responsive"
            value={values.match_result}
            options={MATCH_FILTER_OPTIONS.map((result) => ({ value: result, label: result }))}
            onChange={(match_result: MatchFilter[]) => setValues({ match_result })}
            aria-label="配對結果"
          />
        </FilterItem>
        <FilterItem label="流程狀態">
          <Select<FlowStatus[]>
            mode="multiple"
            allowClear
            placeholder="全部"
            style={{ minWidth: 200 }}
            maxTagCount="responsive"
            value={values.status}
            options={FLOW_STATUS_OPTIONS.map((status) => ({ value: status, label: status }))}
            onChange={(status: FlowStatus[]) => setValues({ status })}
            aria-label="流程狀態"
          />
        </FilterItem>
        <Space size={8}>
          <Typography.Text>投遞日期</Typography.Text>
          <Popover content={DATE_TIP} trigger="click" placement="bottom">
            <Button
              type="text"
              size="small"
              aria-label="投遞日期說明"
              icon={<Info size={14} aria-hidden />}
            />
          </Popover>
          <DatePicker
            format="YYYY/MM/DD"
            placeholder="起"
            value={toDayjs(dateFrom)}
            status={dateMessage === null ? undefined : 'error'}
            onChange={(date: Dayjs | null) => changeDates(date?.format('YYYY-MM-DD') ?? null, dateTo)}
            aria-label="投遞日期（起）"
          />
          <span>–</span>
          <DatePicker
            format="YYYY/MM/DD"
            placeholder="迄"
            value={toDayjs(dateTo)}
            status={dateMessage === null ? undefined : 'error'}
            onChange={(date: Dayjs | null) => changeDates(dateFrom, date?.format('YYYY-MM-DD') ?? null)}
            aria-label="投遞日期（迄）"
          />
        </Space>
        {values.parse_failed ? (
          <Tag closable color="red" onClose={() => setValues({ parse_failed: false })}>
            履歷資料不完整
          </Tag>
        ) : null}
        {showClear ? <Button onClick={handleClear}>清除篩選</Button> : null}
      </Space>
      {dateMessage !== null ? (
        <div role="alert" style={{ marginTop: 8 }}>
          <Typography.Text type="danger">{dateMessage}</Typography.Text>
        </div>
      ) : null}
    </div>
  );
}
