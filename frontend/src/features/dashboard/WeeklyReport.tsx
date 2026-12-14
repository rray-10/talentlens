// 週報統計：工具列（起日、迄日、對比期間、職缺、匯出 PDF）、四張摘要卡、置中漏斗、履歷來源報表、
// 各職缺比較、結案數與各狀態人數。對比期間與收件趨勢相同：關閉、去年同期、自訂起日（等長）。
import { Button, Card, Col, Input, Row, Select, Skeleton, Space, Table, Tooltip, Typography } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { Info } from 'lucide-react';
import type { CompareSpec } from './dashboardService';
import { FunnelChart } from './FunnelChart';
import { formatRate } from './period';
import type { FunnelRow, FunnelTotal, JobOption, LabelCount, Period, SourceRow, WeeklyReport as Report } from './types';

export interface WeeklyReportProps {
  report: Report | undefined;
  periodError: string | null;
  period: Period;
  jobs: JobOption[];
  selectedJobIds: number[];
  compare: CompareSpec;
  exporting: boolean;
  onPeriodChange: (period: Period) => void;
  onJobsChange: (jobIds: number[]) => void;
  onCompareChange: (compare: CompareSpec) => void;
  onExport: () => void;
}

const COMPARE_OPTIONS = [
  { label: '關閉', value: 'off' },
  { label: '去年同期', value: 'lastYear' },
  { label: '自訂起日', value: 'custom' },
];

/** 摘要卡與漏斗四階段一致 */
const STAGE_CARDS: Array<{ key: 'received' | 'matched' | 'interview' | 'hired'; label: string }> = [
  { key: 'received', label: '收到履歷' },
  { key: 'matched', label: '符合' },
  { key: 'interview', label: '面試中' },
  { key: 'hired', label: '已錄取' },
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

const RATE_TITLES = {
  matched: <RateTitle label="符合率" note="符合 ÷ 收到履歷" />,
  interview: <RateTitle label="面試率" note="面試中 ÷ 符合" />,
  hired: <RateTitle label="錄取率" note="已錄取 ÷ 面試中" />,
};

function LabelTable({ title, note, head, rows }: { title: string; note?: string; head: string; rows: LabelCount[] }) {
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
        dataSource={rows}
        locale={{ emptyText: '期間內沒有資料' }}
      />
    </div>
  );
}

/** 履歷來源：每個來源的筆數（橫條）與轉換率；最上方為總計 */
function SourceReportView({ total, rows }: { total: FunnelTotal; rows: SourceRow[] }) {
  const max = Math.max(1, ...rows.map((r) => r.received));
  const columns: ColumnsType<SourceRow> = [
    { title: '來源', dataIndex: 'source', width: 160 },
    {
      title: '收到',
      dataIndex: 'received',
      width: 220,
      align: 'left',
      className: 'tl-num',
      render: (value: number) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ minWidth: 40, textAlign: 'right' }}>{value}</span>
          <div
            aria-hidden="true"
            style={{ height: 10, width: `${(value / max) * 100}%`, minWidth: value > 0 ? 4 : 0, borderRadius: 4, background: 'var(--tl-chart-line)' }}
          />
        </div>
      ),
    },
    { title: '符合', dataIndex: 'matched', width: 80, align: 'right', className: 'tl-num' },
    { title: '面試中', dataIndex: 'interview', width: 90, align: 'right', className: 'tl-num' },
    { title: '已錄取', dataIndex: 'hired', width: 90, align: 'right', className: 'tl-num' },
    { title: RATE_TITLES.matched, key: 'rm', width: 120, align: 'right', className: 'tl-num', render: (_, r) => formatRate(r.rates.matched) },
    { title: RATE_TITLES.interview, key: 'ri', width: 120, align: 'right', className: 'tl-num', render: (_, r) => formatRate(r.rates.interview) },
    { title: RATE_TITLES.hired, key: 'rh', width: 120, align: 'right', className: 'tl-num', render: (_, r) => formatRate(r.rates.hired) },
  ];
  const data: SourceRow[] = [
    ...rows,
    { source: '總計', ...total, received: total.received, matched: total.matched, interview: total.interview, hired: total.hired, rates: total.rates },
  ];
  return (
    <Table<SourceRow>
      className="tl-report-table"
      rowKey="source"
      size="small"
      pagination={false}
      columns={columns}
      scroll={{ x: 'max-content' }}
      rowClassName={(row) => (row.source === '總計' ? 'tl-total-row' : '')}
      dataSource={data}
      locale={{ emptyText: '期間內沒有資料' }}
    />
  );
}

export function WeeklyReport(props: WeeklyReportProps) {
  const { report, periodError, period, jobs, selectedJobIds, compare, exporting, onPeriodChange, onJobsChange, onCompareChange, onExport } = props;
  const compareOn = report?.previous_period !== null && report?.previous_period !== undefined;

  // 各職缺比較：率欄位標示分母
  const compareColumns: ColumnsType<FunnelRow> = [
    { title: '職缺', dataIndex: 'title', width: 220 },
    { title: '收到', dataIndex: 'received', width: 80, align: 'right', className: 'tl-num' },
    { title: '符合', dataIndex: 'matched', width: 80, align: 'right', className: 'tl-num' },
    { title: '面試中', dataIndex: 'interview', width: 90, align: 'right', className: 'tl-num' },
    { title: '已錄取', dataIndex: 'hired', width: 90, align: 'right', className: 'tl-num' },
    { title: RATE_TITLES.matched, key: 'r1', width: 120, align: 'right', className: 'tl-num', render: (_, row) => formatRate(row.rates.matched) },
    { title: RATE_TITLES.interview, key: 'r2', width: 120, align: 'right', className: 'tl-num', render: (_, row) => formatRate(row.rates.interview) },
    { title: RATE_TITLES.hired, key: 'r3', width: 120, align: 'right', className: 'tl-num', render: (_, row) => formatRate(row.rates.hired) },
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
        {/* 工具列：起日、迄日、對比期間、職缺、匯出 */}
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
        </Space>

        {periodError && <Typography.Text type="danger">{periodError}</Typography.Text>}

        {!report && !periodError && <Skeleton active paragraph={{ rows: 6 }} />}

        {report && !periodError && (
          <>
            <Typography.Text type="secondary" style={{ fontSize: 13, marginTop: -12 }}>
              {compareOn && report.previous_period
                ? `對比期間：${report.previous_period.start} ～ ${report.previous_period.end}`
                : '未設定對比期間'}
            </Typography.Text>

            <Row gutter={[16, 16]}>
              {STAGE_CARDS.map(({ key, label }) => {
                const current = report.funnel.total[key];
                const previous = report.previous_funnel?.total[key];
                return (
                  <Col xs={12} xl={6} key={key}>
                    <Card size="small" styles={{ body: { padding: 16 } }}>
                      <Typography.Text type="secondary" style={{ fontSize: 14 }}>{label}</Typography.Text>
                      <div className="tl-num" style={{ fontSize: 28, fontWeight: 700, lineHeight: 1.2 }}>{current}</div>
                      {previous !== undefined && (
                        <Typography.Text type="secondary" style={{ fontSize: 13 }}>
                          對比 <span className="tl-num">{previous}</span>（{diffText(current, previous)}）
                        </Typography.Text>
                      )}
                    </Card>
                  </Col>
                );
              })}
            </Row>

            <div>
              <SectionTitle
                title="漏斗"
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

            <div>
              <SectionTitle title="履歷來源" info="來源指履歷的進件管道（例如 104、111、小雞上工、內推、自行投遞）。率的算法與各職缺比較相同。" />
              <SourceReportView total={report.sources.total} rows={report.sources.by_source} />
            </div>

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
                dataSource={[...report.funnel.by_job, ...totalRow]}
                locale={{ emptyText: '期間內沒有資料' }}
              />
            </div>

            <Row gutter={[24, 24]}>
              <Col xs={24} xl={12}>
                <LabelTable title="結案數（依原因）" head="結案原因" rows={report.close_reasons} />
              </Col>
              <Col xs={24} xl={12}>
                <LabelTable title="各狀態人數" note={`（截至 ${report.generated_at}，目前狀態）`} head="狀態" rows={report.status_counts} />
              </Col>
            </Row>
          </>
        )}
      </Space>
    </Card>
  );
}
