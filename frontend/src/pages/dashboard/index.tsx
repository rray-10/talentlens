// P02 首頁（儀表板）：即時工作概況（四張卡片、近四週趨勢）與週報統計。
// 不顯示大標題；頁面識別由導覽與 document 標題提供。資料為 Mock Data，見 features/dashboard/dashboardService.ts。
import { useMemo, useState } from 'react';
import { keepPreviousData, useMutation, useQueries, useQuery } from '@tanstack/react-query';
import { message, Skeleton, Space, Typography } from 'antd';
import { ErrorPanel } from '../../components/ErrorPanel';
import { useAuthContext } from '../../auth/AuthProvider';
import { StatCards } from '../../features/dashboard/StatCards';
import { TrendChart, type TrendSeries } from '../../features/dashboard/TrendChart';
import { WeeklyReport } from '../../features/dashboard/WeeklyReport';
import { downloadReportPdf, getCards, getJobs, getReport, getTrend } from '../../features/dashboard/dashboardService';
import { lastWeekPeriod, taipeiToday, thisMonday, validatePeriod } from '../../features/dashboard/period';
import type { Period } from '../../features/dashboard/types';

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : '讀取資料時發生錯誤';
}

export function DashboardPage() {
  // 今天以台北時間計算；頁面載入時固定，避免跨日時數字跳動
  const today = useMemo(() => taipeiToday(), []);
  const [trendJobIds, setTrendJobIds] = useState<number[]>([]);
  const [reportJobIds, setReportJobIds] = useState<number[]>([]);
  const [period, setPeriod] = useState<Period>(() => lastWeekPeriod(today));
  const periodError = validatePeriod(period);

  const jobsQuery = useQuery({ queryKey: ['dashboard', 'jobs'], queryFn: getJobs });
  const cardsQuery = useQuery({ queryKey: ['dashboard', 'cards'], queryFn: getCards });
  // 趨勢圖：未選職缺時查總計；多選時每個職缺各查一次，各自一條線
  const trendTotalQuery = useQuery({
    queryKey: ['dashboard', 'trend', thisMonday(today), 'total'],
    queryFn: () => getTrend([], thisMonday(today)),
    enabled: trendJobIds.length === 0,
  });
  const trendJobQueries = useQueries({
    queries: trendJobIds.map((id) => ({
      queryKey: ['dashboard', 'trend', thisMonday(today), 'job', id],
      queryFn: () => getTrend([id], thisMonday(today)),
    })),
  });
  const reportQuery = useQuery({
    queryKey: ['dashboard', 'report', period.start, period.end, reportJobIds],
    queryFn: () => getReport(period, reportJobIds),
    enabled: periodError === null,
    placeholderData: keepPreviousData,
  });

  const { user } = useAuthContext();
  const exportMutation = useMutation({
    mutationFn: () => downloadReportPdf(period, reportJobIds),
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

  const jobTitle = (id: number) => jobsQuery.data?.find((j) => j.id === id)?.title ?? `職缺 ${id}`;
  const trendSeries: TrendSeries[] =
    trendJobIds.length === 0
      ? [{ key: 'total', label: '全部職缺總計', weeks: trendTotalQuery.data ?? [] }]
      : trendJobIds.map((id, i) => ({
          key: String(id),
          label: jobTitle(id),
          weeks: trendJobQueries[i]?.data ?? [],
        }));
  const trendError = trendJobIds.length === 0 ? trendTotalQuery.error : trendJobQueries.find((q) => q.error)?.error;
  const retryTrend = () => {
    if (trendJobIds.length === 0) {
      void trendTotalQuery.refetch();
    } else {
      trendJobQueries.forEach((q) => void q.refetch());
    }
  };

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

          {trendError ? (
            <ErrorPanel message={errorText(trendError)} onRetry={retryTrend} />
          ) : (
            <TrendChart series={trendSeries} jobs={jobsQuery.data ?? []} selectedJobIds={trendJobIds} onChange={setTrendJobIds} />
          )}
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
