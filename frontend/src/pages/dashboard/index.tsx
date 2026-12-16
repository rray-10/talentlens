// P02 首頁（儀表板）：即時工作概況（四張卡片）、收件趨勢與週報統計。
// 不顯示大標題；頁面識別由導覽與 document 標題提供。資料來自 /api/dashboard，見 features/dashboard/dashboardService.ts。
import { useMemo, useState } from 'react';
import { keepPreviousData, useMutation, useQueries, useQuery } from '@tanstack/react-query';
import { message, Skeleton, Space, Typography } from 'antd';
import { ErrorPanel } from '../../components/ErrorPanel';
import { useAuthContext } from '../../auth/AuthProvider';
import { StatCards } from '../../features/dashboard/StatCards';
import { TrendChart, type TrendControls, type TrendSeries } from '../../features/dashboard/TrendChart';
import { addDays, compareRangeFor, rangeForPreset } from '../../features/dashboard/trend';
import { WeeklyReport } from '../../features/dashboard/WeeklyReport';
import { downloadReportExcel, downloadReportPdf, getCards, getJobs, getReport, getTrendRange, type CompareSpec } from '../../features/dashboard/dashboardService';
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
    jobIds: [],
    compareMode: 'off',
    compareStart: addDays(today, -365),
  }));
  const [reportJobIds, setReportJobIds] = useState<number[]>([]);
  const [period, setPeriod] = useState<Period>(() => lastWeekPeriod(today));
  const [weeklyCompare, setWeeklyCompare] = useState<CompareSpec>(() => ({ mode: 'off', start: addDays(today, -371) }));
  const periodError = validatePeriod(period);

  const jobsQuery = useQuery({ queryKey: ['dashboard', 'jobs'], queryFn: getJobs });
  const cardsQuery = useQuery({ queryKey: ['dashboard', 'cards'], queryFn: getCards });
  // 收件趨勢：全部來自後端（/api/dashboard/trend/range）；分桶與比較期在後端計算
  const trendJobIds = trendControls.jobIds;
  const { range, granularity } = rangeForPreset(trendControls.preset, today, trendControls.custom);
  const compareRange = compareRangeFor(trendControls.compareMode, range, trendControls.compareStart);
  // 多選職缺時每個職缺各一條線：每個職缺各查一次（未選職缺則查全部總計）
  const seriesIds: Array<number | null> = trendJobIds.length > 1 ? trendJobIds : [trendJobIds[0] ?? null];
  const trendQueries = useQueries({
    queries: seriesIds.map((id) => ({
      queryKey: ['dashboard', 'trend', range.start, range.end, granularity, id ?? 'all'],
      queryFn: () => getTrendRange(range, granularity, id === null ? [] : [id]),
      placeholderData: keepPreviousData,
    })),
  });
  const compareTrendQueries = useQueries({
    queries: seriesIds.map((id) => ({
      queryKey: ['dashboard', 'trend', 'compare', compareRange?.start ?? '', compareRange?.end ?? '', granularity, id ?? 'all'],
      queryFn: () => getTrendRange(compareRange!, granularity, id === null ? [] : [id]),
      enabled: compareRange !== null,
      placeholderData: keepPreviousData,
    })),
  });
  const reportQuery = useQuery({
    queryKey: ['dashboard', 'report', period.start, period.end, reportJobIds, weeklyCompare.mode, weeklyCompare.start],
    queryFn: () => getReport(period, reportJobIds, weeklyCompare),
    enabled: periodError === null,
    placeholderData: keepPreviousData,
  });

  const { user } = useAuthContext();
  const exportExcelMutation = useMutation({
    mutationFn: () => downloadReportExcel(period, reportJobIds, weeklyCompare),
    onSuccess: (blob) => {
      const compact = (iso: string) => iso.replace(/-/g, '');
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `招募統計_${compact(period.start)}_${compact(period.end)}.xlsx`;
      a.click();
      URL.revokeObjectURL(url);
    },
    onError: (error: Error) => message.error(`匯出失敗：${error.message}`),
  });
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

  const jobTitle = (id: number | null): string =>
    id === null ? '全部職缺（總計）' : (jobsQuery.data?.find((j) => j.id === id)?.title ?? `職缺 ${id}`);
  const trendSeries: TrendSeries[] = seriesIds.map((id, i) => ({
    key: String(id ?? 'all'),
    label: jobTitle(id),
    color: `var(--tl-series-${i % 6})`,
    current: trendQueries[i]?.data ?? [],
    compare: compareRange ? (compareTrendQueries[i]?.data ?? []) : null,
  }));
  const trendFailed = trendQueries.some((q) => q.error !== null) || compareTrendQueries.some((q) => q.error !== null);

  return (
    <Space direction="vertical" size={32} style={{ width: '100%' }}>
      <section aria-label="首頁即時卡片">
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
            series={trendSeries}
            granularity={granularity}
            compareText={compareRange ? `${compareRange.start.replace(/-/g, '/')}–${compareRange.end.replace(/-/g, '/')}` : null}
            mockNotice={null}
            error={trendFailed}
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
            exportingExcel={exportExcelMutation.isPending}
            onExportExcel={() => exportExcelMutation.mutate()}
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
