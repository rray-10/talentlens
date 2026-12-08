// P03 篩選列：應徵職缺、來源管道、狀態、收信日期、年資、清除篩選，以及首頁帶入的「解析失敗」隱藏條件。
// P05 已封存（欣芮）可重用：傳入同一組網址狀態，並把 statusLabel 改成「狀態（封存前）」。
import { useEffect, useState } from 'react';
import { Button, DatePicker, InputNumber, Select, Space, Tag, Typography } from 'antd';
import dayjs, { type Dayjs } from 'dayjs';
import type { JobOption } from '../../api/resumes';
import {
  RESUME_STATUS,
  SOURCE_CHANNELS,
  type ResumeStatus,
  type SourceChannel,
} from '../../lib/constants';
import type { QueryPatch } from '../../lib/query-state';
import { hasActiveFilters, type RESUME_LIST_QUERY, type ResumeListQuery } from './listQuery';
import { useDebouncedCallback } from './useDebouncedCallback';

const EXPERIENCE_DELAY_MS = 300;
const UNCLASSIFIED = 'unclassified';
const ALL = '';

export interface ResumeFilterBarProps {
  values: ResumeListQuery;
  setValues: (patch: QueryPatch<typeof RESUME_LIST_QUERY>) => void;
  clearFilters: () => void;
  jobOptions: JobOption[];
  jobOptionsLoading?: boolean;
  statusLabel?: string;
}

function toDayjs(value: string | null): Dayjs | null {
  return value === null ? null : dayjs(value);
}

function dateError(from: string | null, to: string | null): string | null {
  return from !== null && to !== null && to < from ? '迄日不可早於起日' : null;
}

function experienceError(min: number | null, max: number | null): string | null {
  return min !== null && max !== null && max < min ? '年資上限不可小於下限' : null;
}

export function ResumeFilterBar({
  values,
  setValues,
  clearFilters,
  jobOptions,
  jobOptionsLoading = false,
  statusLabel = '狀態',
}: ResumeFilterBarProps) {
  // 日期與年資先存在畫面上，驗證通過才寫進網址（不合法時顯示錯誤、不查詢）
  const [dateFrom, setDateFrom] = useState(values.received_from);
  const [dateTo, setDateTo] = useState(values.received_to);
  const [expMin, setExpMin] = useState(values.exp_min);
  const [expMax, setExpMax] = useState(values.exp_max);

  // 網址被外部改變（清除篩選、首頁帶入、上一頁）時同步
  useEffect(() => {
    setDateFrom(values.received_from);
    setDateTo(values.received_to);
  }, [values.received_from, values.received_to]);
  useEffect(() => {
    setExpMin(values.exp_min);
    setExpMax(values.exp_max);
  }, [values.exp_min, values.exp_max]);

  const dateMessage = dateError(dateFrom, dateTo);
  const experienceMessage = experienceError(expMin, expMax);

  const commitExperience = useDebouncedCallback((min: number | null, max: number | null) => {
    if (experienceError(min, max) === null) {
      setValues({ exp_min: min, exp_max: max });
    }
  }, EXPERIENCE_DELAY_MS);

  const changeDates = (from: string | null, to: string | null) => {
    setDateFrom(from);
    setDateTo(to);
    if (dateError(from, to) === null) {
      setValues({ received_from: from, received_to: to });
    }
  };

  const changeExperience = (min: number | null, max: number | null) => {
    setExpMin(min);
    setExpMax(max);
    commitExperience.run(min, max);
  };

  const showClear = hasActiveFilters(values) || dateMessage !== null || experienceMessage !== null;

  const handleClear = () => {
    commitExperience.cancel();
    setDateFrom(null);
    setDateTo(null);
    setExpMin(null);
    setExpMax(null);
    clearFilters();
  };

  const jobSelectOptions = [
    { value: ALL, label: '全部' },
    ...jobOptions.map((job) => ({
      value: job.id === null ? UNCLASSIFIED : String(job.id),
      label: job.title,
    })),
  ];

  return (
    <div style={{ marginBottom: 16 }}>
      <Space wrap size={[16, 8]} align="center">
        <Space size={8}>
          <Typography.Text>應徵職缺</Typography.Text>
          <Select
            style={{ width: 180 }}
            value={values.job}
            loading={jobOptionsLoading}
            options={jobSelectOptions}
            onChange={(job: string) => setValues({ job })}
            aria-label="應徵職缺"
          />
        </Space>
        <Space size={8}>
          <Typography.Text>來源管道</Typography.Text>
          <Select<SourceChannel | typeof ALL>
            style={{ width: 140 }}
            value={values.source ?? ALL}
            options={[
              { value: ALL, label: '全部' },
              ...SOURCE_CHANNELS.map((source) => ({ value: source, label: source })),
            ]}
            onChange={(source) => setValues({ source: source === ALL ? null : source })}
            aria-label="來源管道"
          />
        </Space>
        <Space size={8}>
          <Typography.Text>{statusLabel}</Typography.Text>
          <Select<ResumeStatus | typeof ALL>
            style={{ width: 130 }}
            value={values.status ?? ALL}
            options={[
              { value: ALL, label: '全部' },
              ...RESUME_STATUS.map((status) => ({ value: status, label: status })),
            ]}
            onChange={(status) => setValues({ status: status === ALL ? null : status })}
            aria-label={statusLabel}
          />
        </Space>
        <Space size={8}>
          <Typography.Text>收信日期</Typography.Text>
          <DatePicker
            format="YYYY/MM/DD"
            placeholder="起"
            value={toDayjs(dateFrom)}
            status={dateMessage === null ? undefined : 'error'}
            onChange={(date: Dayjs | null) => changeDates(date?.format('YYYY-MM-DD') ?? null, dateTo)}
            aria-label="收信日期（起）"
          />
          <span>–</span>
          <DatePicker
            format="YYYY/MM/DD"
            placeholder="迄"
            value={toDayjs(dateTo)}
            status={dateMessage === null ? undefined : 'error'}
            onChange={(date: Dayjs | null) => changeDates(dateFrom, date?.format('YYYY-MM-DD') ?? null)}
            aria-label="收信日期（迄）"
          />
        </Space>
        <Space size={8}>
          <Typography.Text>年資</Typography.Text>
          <InputNumber<number>
            style={{ width: 80 }}
            min={0}
            max={50}
            precision={0}
            placeholder="下限"
            value={expMin}
            status={experienceMessage === null ? undefined : 'error'}
            onChange={(min) => changeExperience(min, expMax)}
            aria-label="年資下限"
          />
          <span>–</span>
          <InputNumber<number>
            style={{ width: 80 }}
            min={0}
            max={50}
            precision={0}
            placeholder="上限"
            value={expMax}
            status={experienceMessage === null ? undefined : 'error'}
            onChange={(max) => changeExperience(expMin, max)}
            aria-label="年資上限"
          />
          <Typography.Text type="secondary">年</Typography.Text>
        </Space>
        {values.parse_failed ? (
          <Tag closable color="red" onClose={() => setValues({ parse_failed: false })}>
            解析失敗
          </Tag>
        ) : null}
        {showClear ? <Button onClick={handleClear}>清除篩選</Button> : null}
      </Space>
      {dateMessage !== null || experienceMessage !== null ? (
        <div role="alert" style={{ marginTop: 8 }}>
          <Typography.Text type="danger">
            {[dateMessage, experienceMessage].filter((m) => m !== null).join('；')}
          </Typography.Text>
        </div>
      ) : null}
    </div>
  );
}
