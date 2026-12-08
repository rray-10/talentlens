// P02 首頁儀表板（前端 D，交接後由阿圭負責）
// 四張即時卡片、近四週收件趨勢、週報統計。資料來源目前為假資料，見 features/dashboard/dashboardService.ts。
import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Space } from 'antd';
import { PageHeader } from '../../components/PageHeader';
import { StatCards } from '../../features/dashboard/StatCards';
import { TrendChart } from '../../features/dashboard/TrendChart';
import { WeeklyReport } from '../../features/dashboard/WeeklyReport';
import { getCards, getJobs, getReport, getTrend } from '../../features/dashboard/dashboardService';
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
  const trendQuery = useQuery({
    queryKey: ['dashboard', 'trend', thisMonday(today), trendJobIds],
    queryFn: () => getTrend(trendJobIds, thisMonday(today)),
  });
  const reportQuery = useQuery({
    queryKey: ['dashboard', 'report', period.start, period.end, reportJobIds],
    queryFn: () => getReport(period, reportJobIds),
    enabled: periodError === null,
  });

  return (
    <>
      <PageHeader title="首頁" />
      <Space direction="vertical" size={24} style={{ width: '100%' }}>
        {cardsQuery.data && <StatCards cards={cardsQuery.data} />}

        <TrendChart
          weeks={trendQuery.data ?? []}
          jobs={jobsQuery.data ?? []}
          selectedJobIds={trendJobIds}
          onChange={setTrendJobIds}
        />

        <WeeklyReport
          report={reportQuery.data}
          loading={reportQuery.isFetching}
          period={period}
          periodError={periodError}
          jobs={jobsQuery.data ?? []}
          selectedJobIds={reportJobIds}
          onPeriodChange={setPeriod}
          onJobsChange={setReportJobIds}
        />
      </Space>
    </>
  );
}
