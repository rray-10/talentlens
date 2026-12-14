// P02 首頁（儀表板）：即時工作概況（四張卡片）、收件趨勢與週報統計。
// 不顯示大標題；頁面識別由導覽與 document 標題提供。資料來自 /api/dashboard，見 features/dashboard/dashboardService.ts。
import { useMemo, useState } from 'react';
import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query';
import { message, Skeleton, Space, Typography } from 'antd';
import { ErrorPanel } from '../../components/ErrorPanel';
import { useAuthContext } from '../../auth/AuthProvider';
import { StatCards } from '../../features/dashboard/StatCards';
import { TrendChart, type TrendControls } from '../../features/dashboard/TrendChart';
import { addDays, compareRangeFor, makeBuckets, mockCount, rangeForPreset, type Bucket } from '../../features/dashboard/trend';
import { WeeklyReport } from '../../features/dashboard/WeeklyReport';
import { downloadReportPdf, getCards, getJobs, getReport, getTrend, type CompareSpec } from '../../features/dashboard/dashboardService';
import { lastWeekPeriod, taipeiToday, validatePeriod } from '../../features/dashboard/period';
import type { Period } from '../../features/dashboard/types';

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : '讀取資料時發生錯誤';
}

export function DashboardPage() {
  // 今天以台北時間計算；頁面載入時固定，避免跨日時數字跳動
  const today = useMemo(() => taipeiToday(), []);
  const [trendControls, setTrendControls] = useState<TrendControls>(() => ({
    preset: 'weeks4',
    custom: { start: addDays(today, -29), end: today },
    jobId: null,
    compareMode: 'off',
    compareStart: addDays(today, -365),
  }));
  const [reportJobIds, setReportJobIds] = useState<number[]>([]);
  const [period, setPeriod] = useState<Period>(() => lastWeekPeriod(today));
  const [weeklyCompare, setWeeklyCompare] = useState<CompareSpec>(() => ({ mode: 'off', start: addDays(today, -371) }));
  const periodError = validatePeriod(period);

  const jobsQuery = useQuery({ queryKey: ['dashboard', 'jobs'], queryFn: getJobs });
  const cardsQuery = useQuery({ queryKey: ['dashboard', 'cards'], queryFn: getCards });
  // 收件趨勢：近四週為真資料（/api/dashboard/trend）；其餘期間與比較期為示意資料（見 trend.ts）
  const trendJobId = trendControls.jobId;
  const trendQuery = useQuery({
    queryKey: ['dashboard', 'trend', trendJobId ?? 'all'],
    queryFn: () => getTrend(trendJobId === null ? [] : [trendJobId]),
    enabled: trendControls.preset === 'weeks4',
  });
  const reportQuery = useQuery({
    queryKey: ['dashboard', 'report', period.start, period.end, reportJobIds, weeklyCompare.mode, weeklyCompare.start],
    queryFn: () => getReport(period, reportJobIds, weeklyCompare),
    enabled: periodError === null,
    placeholderData: keepPreviousData,
  });

  const { user } = useAuthContext();
  const exportMutation = useMutation({
    mutationFn: () => downloadReportPdf(period, reportJobIds, weeklyCompare),
    onSuccess: (blob) => {
      const compact = (iso: string) => iso.replace(/-/g, '');
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `招募統計_${compact(period.start)}_${compact(period.end)}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    },
    onError: (error: Error) => message.error(`匯出失敗：${error.message}`),
  });

  // 依期間與比較設定算出本期與比較期的分桶
  const { range, granularity } = rangeForPreset(trendControls.preset, today, trendControls.custom);
  const buckets = makeBuckets(range, granularity, today);
  const compareRange = compareRangeFor(trendControls.compareMode, range, trendControls.compareStart);
  const compareBuckets = compareRange ? makeBuckets(compareRange, granularity, today) : null;
  const jobKey = String(trendJobId ?? 'all');
  const currentBuckets: Bucket[] = buckets.map((b, i) => ({
    ...b,
    count:
      trendControls.preset === 'weeks4'
        ? (trendQuery.data?.[i]?.count ?? null)
        : mockCount(b.start, `${jobKey}|${trendControls.preset}`),
  }));
  const compareBucketsWithCount: Bucket[] | null = compareBuckets
    ? compareBuckets.map((b) => ({ ...b, count: mockCount(b.start, `cmp|${jobKey}|${trendControls.compareMode}`) }))
    : null;
  const usesMock = trendControls.preset !== 'weeks4' || compareRange !== null;

  return (
    <Space direction="vertical" size={32} style={{ width: '100%' }}>
      <section aria-labelledby="realtime-title">
        <Typography.Title id="realtime-title" level={2} style={{ fontSize: 20, fontWeight: 600, margin: '0 0 16px' }}>
          即時工作概況
        </Typography.Title>
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          {cardsQuery.error ? (
            <ErrorPanel message={errorText(cardsQuery.error)} onRetry={() => void cardsQuery.refetch()} />
          ) : cardsQuery.data ? (
            <StatCards cards={cardsQuery.data} today={today} />
          ) : (
            <Skeleton active paragraph={{ rows: 2 }} />
          )}

          <TrendChart
            controls={trendControls}
            onControlsChange={(patch) => setTrendControls((prev) => ({ ...prev, ...patch }))}
            jobs={jobsQuery.data ?? []}
            current={currentBuckets}
            compare={compareBucketsWithCount}
            granularity={granularity}
            compareText={compareRange ? `${compareRange.start.replace(/-/g, '/')}–${compareRange.end.replace(/-/g, '/')}` : null}
            mockNotice={usesMock ? '示意資料：近半年、近一年、自訂期間與比較期尚未接上後端，數字為示意。' : null}
            error={trendControls.preset === 'weeks4' && trendQuery.error !== null}
          />
        </Space>
      </section>

      <section aria-label="週報統計">
        {reportQuery.error ? (
          <ErrorPanel message={errorText(reportQuery.error)} onRetry={() => void reportQuery.refetch()} />
        ) : (
          <WeeklyReport
            report={reportQuery.data}
            periodError={periodError}
            period={period}
            jobs={jobsQuery.data ?? []}
            selectedJobIds={reportJobIds}
            compare={weeklyCompare}
            onCompareChange={setWeeklyCompare}
            exporting={exportMutation.isPending}
            onPeriodChange={setPeriod}
            onJobsChange={setReportJobIds}
            onExport={() => exportMutation.mutate()}
          />
        )}
      </section>

      {/* 資料範圍備註：小字，不佔版面重點 */}
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        {user?.role === 'admin' ? '資料範圍：全部職缺（包含「未分類」）' : '資料範圍：負責職缺'}
      </Typography.Text>
    </Space>
  );
}
