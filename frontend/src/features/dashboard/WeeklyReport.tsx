// 週報統計：工具列（日期、職缺、清除、匯出 PDF）、四張摘要卡（與漏斗四階段一致）、
// 置中漏斗、各職缺比較、封存原因與各狀態人數。區塊不另加外框，以標題與間距區隔。
import { Button, Card, Col, Input, Row, Select, Skeleton, Space, Table, Tooltip, Typography } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { Info } from 'lucide-react';
import { FunnelChart } from './FunnelChart';
import { formatRate } from './period';
import type { FunnelRow, FunnelTotal, JobOption, LabelCount, Period, WeeklyReport as Report } from './types';

export interface WeeklyReportProps {
  report: Report | undefined;
  periodError: string | null;
  period: Period;
  jobs: JobOption[];
  selectedJobIds: number[];
  exporting: boolean;
  onPeriodChange: (period: Period) => void;
  onJobsChange: (jobIds: number[]) => void;
  onExport: () => void;
}

/** 摘要卡片與漏斗四階段一致 */
const STAGE_CARDS: Array<{ key: keyof FunnelTotal & ('received' | 'forwarded' | 'interview' | 'hired'); label: string }> = [
  { key: 'received', label: '收到履歷' },
  { key: 'forwarded', label: '成功轉寄主管' },
  { key: 'interview', label: '面試中' },
  { key: 'hired', label: '已錄取' },
];

/** 差額文字；差額只表示增減，不直接判斷好壞 */
function diffText(current: number, previous: number): string {
  const d = current - previous;
  return d === 0 ? '±0' : d > 0 ? `+${d}` : `${d}`;
}

function SectionTitle({ title, note, info }: { title: string; note?: string; info?: string }) {
  return (
    <Space size={6} style={{ marginBottom: 12 }}>
      <Typography.Title level={3} style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>
        {title}
      </Typography.Title>
      {note !== undefined && (
        <Typography.Text type="secondary" style={{ fontSize: 13, fontWeight: 400 }}>
          {note}
        </Typography.Text>
      )}
      {info !== undefined && (
        <Tooltip title={info}>
          <Info size={16} aria-label={info} style={{ color: 'var(--tl-muted)' }} />
        </Tooltip>
      )}
    </Space>
  );
}

function LabelTable({ title, note, head, rows }: { title: string; note?: string; head: string; rows: LabelCount[] }) {
  const columns: ColumnsType<LabelCount> = [
    { title: head, dataIndex: 'label' },
    { title: '筆數', dataIndex: 'count', width: 100, align: 'right', className: 'tl-num' },
  ];
  return (
    <div>
      <SectionTitle title={title} note={note} />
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

export function WeeklyReport(props: WeeklyReportProps) {
  const { report, periodError, period, jobs, selectedJobIds, exporting, onPeriodChange, onJobsChange, onExport } = props;

  // 各職缺比較：率欄位標示分母（各率為「與前一階段」的比例，與漏斗百分比的分母不同）
  const compareColumns: ColumnsType<FunnelRow> = [
    { title: '職缺', dataIndex: 'title', width: 220 },
    { title: '收到', dataIndex: 'received', width: 80, align: 'right', className: 'tl-num' },
    { title: '成功轉寄', dataIndex: 'forwarded', width: 100, align: 'right', className: 'tl-num' },
    { title: '面試中', dataIndex: 'interview', width: 90, align: 'right', className: 'tl-num' },
    { title: '已錄取', dataIndex: 'hired', width: 90, align: 'right', className: 'tl-num' },
    {
      title: <RateTitle label="轉寄率" note="成功轉寄 ÷ 收到履歷" />,
      key: 'r1',
      width: 120,
      align: 'right',
      className: 'tl-num',
      render: (_, row) => formatRate(row.rates.forwarded),
    },
    {
      title: <RateTitle label="面試率" note="面試中 ÷ 成功轉寄" />,
      key: 'r2',
      width: 120,
      align: 'right',
      className: 'tl-num',
      render: (_, row) => formatRate(row.rates.interview),
    },
    {
      title: <RateTitle label="錄用率" note="已錄取 ÷ 面試中" />,
      key: 'r3',
      width: 120,
      align: 'right',
      className: 'tl-num',
      render: (_, row) => formatRate(row.rates.hired),
    },
  ];

  const totalRow: FunnelRow[] = report
    ? [
        {
          job_id: -1,
          title: '總計',
          received: report.funnel.total.received,
          forwarded: report.funnel.total.forwarded,
          interview: report.funnel.total.interview,
          hired: report.funnel.total.hired,
          rates: report.funnel.total.rates,
        },
      ]
    : [];

  return (
    <Card title="週報統計">
      <Space direction="vertical" size={24} style={{ width: '100%' }}>
        {/* 工具列：高度與間距一致 */}
        <Space wrap align="end" size={16}>
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 13 }}>起日</Typography.Text>
            <Input type="date" value={period.start} onChange={(e) => onPeriodChange({ ...period, start: e.target.value })} />
          </div>
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 13 }}>迄日</Typography.Text>
            <Input type="date" value={period.end} onChange={(e) => onPeriodChange({ ...period, end: e.target.value })} />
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
              與上一期比較：{report.previous_period.start} ～ {report.previous_period.end}
            </Typography.Text>

            <Row gutter={[16, 16]}>
              {STAGE_CARDS.map(({ key, label }) => {
                const current = report.funnel.total[key];
                const previous = report.previous_funnel.total[key];
                return (
                  <Col xs={12} xl={6} key={key}>
                    <Card size="small" styles={{ body: { padding: 16 } }}>
                      <Typography.Text type="secondary" style={{ fontSize: 14 }}>{label}</Typography.Text>
                      <div className="tl-num" style={{ fontSize: 28, fontWeight: 700, lineHeight: 1.2 }}>{current}</div>
                      <Typography.Text type="secondary" style={{ fontSize: 13 }}>
                        上一期 <span className="tl-num">{previous}</span>（{diffText(current, previous)}）
                      </Typography.Text>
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
                <LabelTable title="封存數（依原因）" head="封存原因" rows={report.archive_reasons} />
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
