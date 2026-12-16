// 週報統計：工具列（起日、迄日、對比期間、職缺、匯出 PDF）、四張摘要卡、置中漏斗、履歷來源報表、
// 各職缺比較、結案數與各狀態人數。對比期間與收件趨勢相同：關閉、去年同期、自訂起日（等長）。
import { useMemo, useState } from 'react';
import { Button, Card, Col, Input, Row, Select, Skeleton, Space, Table, Tooltip, Typography } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { Info } from 'lucide-react';
import type { CompareSpec } from './dashboardService';
import { ChannelTable, SourceDonut } from './ChannelSection';
import { CrossMatrix } from './CrossMatrix';
import { FunnelChart } from './FunnelChart';
import { InfoTip } from './InfoTip';
import { formatRate } from './period';
import type { FunnelRow, JobOption, LabelCount, Period, WeeklyReport as Report } from './types';

export interface WeeklyReportProps {
  report: Report | undefined;
  periodError: string | null;
  period: Period;
  jobs: JobOption[];
  selectedJobIds: number[];
  compare: CompareSpec;
  exporting: boolean;
  exportingExcel: boolean;
  onPeriodChange: (period: Period) => void;
  onJobsChange: (jobIds: number[]) => void;
  onCompareChange: (compare: CompareSpec) => void;
  onExport: () => void;
  onExportExcel: () => void;
}

const COMPARE_OPTIONS = [
  { label: '關閉', value: 'off' },
  { label: '去年同期', value: 'lastYear' },
  { label: '自訂起日', value: 'custom' },
];

/** 四張摘要卡：數字大、率小；率的說明放在提示中（含舉例） */
const KPI_CARDS: Array<{
  key: 'received' | 'matched' | 'interview' | 'hired';
  label: string;
  rateLabel?: string;
  rateKey?: 'matched' | 'interview' | 'hired';
  info?: string;
}> = [
  {
    key: 'received',
    label: '收到履歷',
    info: '期間內收到的履歷總數（不含非應徵信）。舉例：本期收到 40 份履歷，即顯示 40。',
  },
  {
    key: 'matched',
    label: '符合',
    rateLabel: '符合率',
    rateKey: 'matched',
    info: '符合率 = 符合 ÷ 收到履歷。舉例：收到 40 份、符合 16 份，符合率為 40.0%。',
  },
  {
    key: 'interview',
    label: '已安排面試',
    rateLabel: '邀約成功率',
    rateKey: 'interview',
    info: '邀約成功率 = 已安排面試 ÷ 符合。舉例：符合 16 份、已安排面試 8 份，邀約成功率為 50.0%。',
  },
  {
    key: 'hired',
    label: '已錄取',
    rateLabel: '錄取率',
    rateKey: 'hired',
    info: '錄取率 = 已錄取 ÷ 已安排面試。舉例：已安排面試 8 份、已錄取 2 份，錄取率為 25.0%。',
  },
];

/** 差額文字；差額只表示增減，不直接判斷好壞 */
function diffText(current: number, previous: number): string {
  const d = current - previous;
  return d === 0 ? '±0' : d > 0 ? `+${d}` : `${d}`;
}

function SectionTitle({ title, info }: { title: string; info?: string }) {
  return (
    <Space size={6} style={{ marginBottom: 12 }}>
      <Typography.Title level={3} style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>
        {title}
      </Typography.Title>
      {info !== undefined && (
        <Tooltip title={info}>
          <Info size={16} aria-label={info} style={{ color: 'var(--tl-muted)' }} />
        </Tooltip>
      )}
    </Space>
  );
}

/** 率欄位標題：文字加說明提示，寫明分母 */
function RateTitle({ label, note }: { label: string; note: string }) {
  return (
    <Tooltip title={`${label} = ${note}`}>
      <span>
        {label} <Info size={12} aria-label={`${label}計算方式：${note}`} style={{ verticalAlign: 'middle' }} />
      </span>
    </Tooltip>
  );
}

type JobSortKey = 'received' | 'matched' | 'interview' | 'hired' | 'r1' | 'r2' | 'r3';

function jobSortValue(row: FunnelRow, key: JobSortKey): number | null {
  switch (key) {
    case 'received': return row.received;
    case 'matched': return row.matched;
    case 'interview': return row.interview;
    case 'hired': return row.hired;
    case 'r1': return row.rates.matched;
    case 'r2': return row.rates.interview;
    case 'r3': return row.rates.hired;
  }
}

const RATE_TITLES = {
  matched: <RateTitle label="符合率" note="符合 ÷ 收到履歷" />,
  interview: <RateTitle label="邀約成功率" note="已安排面試 ÷ 符合" />,
  hired: <RateTitle label="錄取率" note="已錄取 ÷ 已安排面試" />,
};

function LabelTable({ title, note, head, rows, withTotal = false }: { title: string; note?: string; head: string; rows: LabelCount[]; withTotal?: boolean }) {
  const columns: ColumnsType<LabelCount> = [
    { title: head, dataIndex: 'label' },
    { title: '筆數', dataIndex: 'count', width: 100, align: 'right', className: 'tl-num' },
  ];
  return (
    <div>
      <Space size={6} style={{ marginBottom: 12 }}>
        <Typography.Title level={3} style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>{title}</Typography.Title>
        {note !== undefined && <Typography.Text type="secondary" style={{ fontSize: 13, fontWeight: 400 }}>{note}</Typography.Text>}
      </Space>
      <Table<LabelCount>
        className="tl-report-table"
        rowKey="label"
        size="small"
        pagination={false}
        columns={columns}
        dataSource={withTotal ? [...rows, { label: '總計', count: rows.reduce((acc, r) => acc + r.count, 0) }] : rows}
        rowClassName={(row) => (withTotal && row.label === '總計' ? 'tl-total-row' : '')}
        locale={{ emptyText: '期間內沒有資料' }}
      />
    </div>
  );
}

export function WeeklyReport(props: WeeklyReportProps) {
  const { report, periodError, period, jobs, selectedJobIds, compare, exporting, exportingExcel, onPeriodChange, onJobsChange, onCompareChange, onExport, onExportExcel } = props;
  const compareOn = report?.previous_period !== null && report?.previous_period !== undefined;

  // 各職缺比較：數字欄可排序（點一下降冪、再點升冪、第三下取消）；無資料（—）排最後；總計列固定在最下面
  const [jobSort, setJobSort] = useState<{ key: JobSortKey; order: 'ascend' | 'descend' } | null>(null);
  const sortedJobs = useMemo(() => {
    const rows = report?.funnel.by_job ?? [];
    if (jobSort === null) return rows;
    const dir = jobSort.order === 'ascend' ? 1 : -1;
    return [...rows].sort((a, b) => {
      const x = jobSortValue(a, jobSort.key);
      const y = jobSortValue(b, jobSort.key);
      if (x === null && y === null) return 0;
      if (x === null) return 1;
      if (y === null) return -1;
      return (x - y) * dir;
    });
  }, [report, jobSort]);
  // 率欄位標示分母
  const sortable = (key: JobSortKey) => ({
    sorter: true,
    sortDirections: ['descend', 'ascend'] as ('descend' | 'ascend')[],
    sortOrder: jobSort?.key === key ? jobSort.order : null,
  });
  const compareColumns: ColumnsType<FunnelRow> = [
    { title: '職缺', dataIndex: 'title', width: 220 },
    { title: '收到', key: 'received', dataIndex: 'received', width: 80, align: 'right', className: 'tl-num', ...sortable('received') },
    { title: '符合', key: 'matched', dataIndex: 'matched', width: 80, align: 'right', className: 'tl-num', ...sortable('matched') },
    { title: '已安排面試', key: 'interview', dataIndex: 'interview', width: 90, align: 'right', className: 'tl-num', ...sortable('interview') },
    { title: '已錄取', key: 'hired', dataIndex: 'hired', width: 90, align: 'right', className: 'tl-num', ...sortable('hired') },
    { title: RATE_TITLES.matched, key: 'r1', width: 120, align: 'right', className: 'tl-num', render: (_, row) => formatRate(row.rates.matched), ...sortable('r1') },
    { title: RATE_TITLES.interview, key: 'r2', width: 120, align: 'right', className: 'tl-num', render: (_, row) => formatRate(row.rates.interview), ...sortable('r2') },
    { title: RATE_TITLES.hired, key: 'r3', width: 120, align: 'right', className: 'tl-num', render: (_, row) => formatRate(row.rates.hired), ...sortable('r3') },
  ];

  const totalRow: FunnelRow[] = report
    ? [
        {
          job_id: -1,
          title: '總計',
          received: report.funnel.total.received,
          matched: report.funnel.total.matched,
          interview: report.funnel.total.interview,
          hired: report.funnel.total.hired,
          rates: report.funnel.total.rates,
        },
      ]
    : [];

  return (
    <Card title="週報統計">
      <Space direction="vertical" size={24} style={{ width: '100%' }}>
        {/* 1. 標題與篩選：起日、迄日、對比期間、職缺、匯出 */}
        <Space wrap align="end" size={16}>
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 13 }}>起日</Typography.Text>
            <Input type="date" value={period.start} onChange={(e) => onPeriodChange({ ...period, start: e.target.value })} />
          </div>
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 13 }}>迄日</Typography.Text>
            <Input type="date" value={period.end} onChange={(e) => onPeriodChange({ ...period, end: e.target.value })} />
          </div>
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 13 }}>對比期間</Typography.Text>
            <Space.Compact>
              <Select
                style={{ width: 130 }}
                value={compare.mode}
                options={COMPARE_OPTIONS}
                onChange={(mode: 'off' | 'lastYear' | 'custom') => onCompareChange({ ...compare, mode })}
              />
              {compare.mode === 'custom' && (
                <Input
                  type="date"
                  aria-label="對比起日"
                  value={compare.start}
                  onChange={(e) => e.target.value && onCompareChange({ ...compare, start: e.target.value })}
                />
              )}
            </Space.Compact>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <Typography.Text type="secondary" style={{ fontSize: 13 }}>職缺</Typography.Text>
            <Space.Compact>
              <Select
                mode="multiple"
                showSearch
                style={{ minWidth: 240 }}
                placeholder="全部職缺（總計）"
                value={selectedJobIds}
                onChange={(values: number[]) => onJobsChange(values)}
                optionFilterProp="label"
                options={jobs.map((j) => ({ label: j.title, value: j.id }))}
                maxTagCount={2}
                maxTagPlaceholder={(omitted) => `+${omitted.length}`}
              />
              <Button onClick={() => onJobsChange([])} disabled={selectedJobIds.length === 0}>
                清除
              </Button>
            </Space.Compact>
          </div>
          <Button onClick={onExport} loading={exporting} disabled={!report || periodError !== null || exporting}>
            {exporting ? '匯出中…' : '匯出 PDF'}
          </Button>
          <Button onClick={onExportExcel} loading={exportingExcel} disabled={!report || periodError !== null || exportingExcel}>
            {exportingExcel ? '匯出中…' : '匯出 Excel'}
          </Button>
        </Space>
        <Typography.Text type="secondary" style={{ fontSize: 13, marginTop: -12 }}>
          依收件期間篩選，成果追蹤至目前。
        </Typography.Text>

        {periodError && <Typography.Text type="danger">{periodError}</Typography.Text>}

        {!report && !periodError && <Skeleton active paragraph={{ rows: 6 }} />}

        {report && !periodError && (
          <>
            {compareOn && report.previous_period && (
              <Typography.Text type="secondary" style={{ fontSize: 13, marginTop: -12 }}>
                對比期間：{report.previous_period.start} ～ {report.previous_period.end}
              </Typography.Text>
            )}

            {/* 2. 四張摘要卡 */}
            <Row gutter={[16, 16]}>
              {KPI_CARDS.map(({ key, label, rateLabel, rateKey, info }) => {
                const current = report.funnel.total[key];
                const previous = report.previous_funnel?.total[key];
                return (
                  <Col xs={12} xl={6} key={key} style={{ display: 'flex' }}>
                    <Card size="small" style={{ flex: 1 }} styles={{ body: { padding: 16, height: '100%', display: 'flex', flexDirection: 'column', gap: 2 } }}>
                      <Typography.Text type="secondary" style={{ fontSize: 14 }}>{label}</Typography.Text>
                      <div className="tl-num" style={{ fontSize: 32, fontWeight: 700, lineHeight: 1.1, textAlign: 'left' }}>{current}</div>
                      <div style={{ marginTop: 'auto' }}>
                        {rateKey && rateLabel && (
                          <Typography.Text type="secondary" style={{ fontSize: 13, display: 'flex', alignItems: 'center', gap: 4 }}>
                            {rateLabel} <span className="tl-num">{formatRate(report.funnel.total.rates[rateKey])}</span>
                            {info && <InfoTip text={info} label={`${rateLabel}說明`} />}
                          </Typography.Text>
                        )}
                        {previous !== undefined && (
                          <Typography.Text type="secondary" style={{ fontSize: 13, display: 'block' }}>
                            對比 <span className="tl-num">{previous}</span>（{diffText(current, previous)}）
                          </Typography.Text>
                        )}
                      </div>
                    </Card>
                  </Col>
                );
              })}
            </Row>

            {/* 3. 渠道招募成效 */}
            {/* 3–4. 渠道招募成效：左欄圓餅圖與筆數／百分比；右欄渠道表格，下方為職缺 × 渠道交叉分析 */}
            <div>
              <SectionTitle title="渠道招募成效" />
              <Row gutter={[32, 24]}>
                <Col xs={24} xl={9}>
                  <SourceDonut total={report.sources.total} rows={report.sources.by_source} />
                </Col>
                <Col xs={24} xl={15}>
                  <Space direction="vertical" size={24} style={{ width: '100%' }}>
                    <ChannelTable total={report.sources.total} rows={report.sources.by_source} />
                    <CrossMatrix cells={report.cross.cells} sourceRows={report.sources.by_source} selectedJobIds={selectedJobIds} />
                  </Space>
                </Col>
              </Row>
            </div>

            {/* 5. 各職缺招募漏斗（篩選方式不變，僅調整位置） */}
            <div>
              <SectionTitle
                title="各職缺招募漏斗"
                info="累計人數：同一批在期間內收到的履歷，曾到達該階段的人數（含之後又前進的）。百分比以收到履歷為分母。"
              />
              {selectedJobIds.length === 0 ? (
                <FunnelChart title="全部職缺總計" counts={report.funnel.total} />
              ) : (
                <Row gutter={[24, 24]}>
                  {report.funnel.by_job.map((row) => (
                    <Col xs={24} xl={report.funnel.by_job.length === 1 ? 24 : 12} key={row.job_id}>
                      <FunnelChart title={row.title} counts={row} />
                    </Col>
                  ))}
                </Row>
              )}
            </div>

            {/* 6. 各職缺比較 */}
            <div>
              <SectionTitle title="各職缺比較" />
              <Table<FunnelRow>
                className="tl-report-table"
                rowKey="job_id"
                size="small"
                pagination={false}
                columns={compareColumns}
                scroll={{ x: 'max-content' }}
                rowClassName={(row) => (row.job_id === -1 ? 'tl-total-row' : '')}
                onChange={(_pagination, _filters, sorter) => {
                  const current = Array.isArray(sorter) ? sorter[0] : sorter;
                  if (!current || !current.order || current.columnKey === undefined) {
                    setJobSort(null);
                    return;
                  }
                  setJobSort({ key: current.columnKey as JobSortKey, order: current.order });
                }}
                dataSource={[...sortedJobs, ...totalRow]}
                locale={{ emptyText: '期間內沒有資料' }}
              />
            </div>

            {/* 7. 結案原因與各狀態人數 */}
            <Row gutter={[24, 24]}>
              <Col xs={24} xl={12}>
                <LabelTable title="結案數" note="（依原因）" head="結案原因" rows={report.close_reasons} withTotal />
              </Col>
              <Col xs={24} xl={12}>
                <LabelTable title="各狀態人數" note={`（目前狀態，截至 ${report.generated_at}）`} head="目前狀態" rows={report.status_counts} />
              </Col>
            </Row>
          </>
        )}
      </Space>
    </Card>
  );
}
