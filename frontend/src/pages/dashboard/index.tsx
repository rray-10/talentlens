// P02 首頁儀表板（前端 D，交接後由阿圭負責）
// 四張即時卡片、近四週收件趨勢、週報統計。資料來源目前為假資料，見 features/dashboard/dashboardService.ts。
import { useMemo, useState } from 'react';
import { keepPreviousData, useMutation, useQueries, useQuery } from '@tanstack/react-query';
import { message, Space, Typography } from 'antd';
import { useAuthContext } from '../../auth/AuthProvider';
import { PageHeader } from '../../components/PageHeader';
import { StatCards } from '../../features/dashboard/StatCards';
import { TrendChart, type TrendSeries } from '../../features/dashboard/TrendChart';
import { WeeklyReport } from '../../features/dashboard/WeeklyReport';
import { downloadReportPdf, getCards, getJobs, getReport, getTrend } from '../../features/dashboard/dashboardService';
import { lastWeekPeriod, taipeiToday, thisMonday, validatePeriod } from '../../features/dashboard/period';
import type { Period } from '../../features/dashboard/types';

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
  const jobTitle = (id: number) => jobsQuery.data?.find((j) => j.id === id)?.title ?? `職缺 ${id}`;
  const trendSeries: TrendSeries[] =
    trendJobIds.length === 0
      ? [{ key: 'total', label: '全部職缺總計', weeks: trendTotalQuery.data ?? [] }]
      : trendJobIds.map((id, i) => ({
          key: String(id),
          label: jobTitle(id),
          weeks: trendJobQueries[i]?.data ?? [],
        }));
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

  return (
    <>
      <PageHeader title="首頁" />
      <Space direction="vertical" size={24} style={{ width: '100%' }}>
        {cardsQuery.data && <StatCards cards={cardsQuery.data} today={today} />}

        <TrendChart
          series={trendSeries}
          jobs={jobsQuery.data ?? []}
          selectedJobIds={trendJobIds}
          onChange={setTrendJobIds}
        />

        <WeeklyReport
          report={reportQuery.data}
          period={period}
          periodError={periodError}
          jobs={jobsQuery.data ?? []}
          selectedJobIds={reportJobIds}
          exporting={exportMutation.isPending}
          onPeriodChange={setPeriod}
          onJobsChange={setReportJobIds}
          onExport={() => exportMutation.mutate()}
        />

        {/* 資料範圍備註：小字，不佔版面重點 */}
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          {user?.role === 'admin' ? '資料範圍：全部職缺（包含「未分類」）' : '資料範圍：負責職缺'}
        </Typography.Text>
      </Space>
    </>
  );
}
