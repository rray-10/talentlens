// 週報統計：日期區間、摘要與前期比較、漏斗、各職缺比較表、封存原因與狀態。
// 預設區間為上一個完整週；職缺篩選會同時影響這一區的所有數字與之後的 PDF。
import { Button, Card, Col, Input, Row, Select, Space, Statistic, Table, Tooltip, Typography } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { formatRate } from './period';
import type { FunnelRow, JobOption, LabelCount, Period, StageRates, SummaryCounts, WeeklyReport as Report } from './types';

export interface WeeklyReportProps {
  report: Report | undefined;
  loading: boolean;
  period: Period;
  periodError: string | null;
  jobs: JobOption[];
  selectedJobIds: number[];
  onPeriodChange: (period: Period) => void;
  onJobsChange: (jobIds: number[]) => void;
}

const SUMMARY_LABELS: Array<{ key: keyof SummaryCounts; label: string }> = [
  { key: 'received', label: '收到履歷' },
  { key: 'parse_failed', label: '解析失敗' },
  { key: 'forwarded', label: '成功轉寄主管' },
  { key: 'archived', label: '封存' },
];

function diffText(current: number, previous: number): string {
  const d = current - previous;
  return `前期 ${previous}（${d > 0 ? '+' : ''}${d}）`;
}

function LabelTable({ title, head, rows }: { title: string; head: string; rows: LabelCount[] }) {
  const columns: ColumnsType<LabelCount> = [
    { title: head, dataIndex: 'label' },
    { title: '筆數', dataIndex: 'count', width: 100 },
  ];
  return (
    <Card size="small" title={title}>
      <Table<LabelCount>
        rowKey="label"
        size="small"
        pagination={false}
        columns={columns}
        dataSource={rows}
        locale={{ emptyText: '期間內沒有資料' }}
      />
    </Card>
  );
}

export function WeeklyReport(props: WeeklyReportProps) {
  const { report, loading, period, periodError, jobs, selectedJobIds, onPeriodChange, onJobsChange } = props;

  const compareColumns: ColumnsType<FunnelRow> = [
    { title: '職缺', dataIndex: 'title' },
    { title: '收到', dataIndex: 'received', width: 80 },
    { title: '成功轉寄', dataIndex: 'forwarded', width: 100 },
    { title: '面試中', dataIndex: 'interview', width: 90 },
    { title: '已錄取', dataIndex: 'hired', width: 90 },
    { title: '轉寄率', key: 'r1', width: 90, render: (_, row) => formatRate(row.rates.forwarded) },
    { title: '面試率', key: 'r2', width: 90, render: (_, row) => formatRate(row.rates.interview) },
    { title: '錄用率', key: 'r3', width: 90, render: (_, row) => formatRate(row.rates.hired) },
  ];

  const totalRow = report
    ? [
        {
          job_id: -1,
          title: '總計',
          received: report.funnel.total.received,
          forwarded: report.funnel.total.forwarded,
          interview: report.funnel.total.interview,
          hired: report.funnel.total.hired,
          rates: report.funnel.total.rates,
        } satisfies FunnelRow,
      ]
    : [];

  const stages: Array<{ label: string; value: number; rate: StageRates[keyof StageRates]; rateLabel: string }> = report
    ? [
        { label: '收到履歷', value: report.funnel.total.received, rate: null, rateLabel: '' },
        { label: '成功轉寄主管', value: report.funnel.total.forwarded, rate: report.funnel.total.rates.forwarded, rateLabel: '轉寄率' },
        { label: '面試中', value: report.funnel.total.interview, rate: report.funnel.total.rates.interview, rateLabel: '面試率' },
        { label: '已錄取', value: report.funnel.total.hired, rate: report.funnel.total.rates.hired, rateLabel: '錄用率' },
      ]
    : [];
  const maxStage = Math.max(1, ...stages.map((s) => s.value));

  return (
    <Card
      title="週報統計"
      loading={loading}
      extra={
        <Tooltip title="PDF 匯出待後端完成後開放">
          <Button disabled>匯出 PDF</Button>
        </Tooltip>
      }
    >
      <Space direction="vertical" size={16} style={{ width: '100%' }}>
        <Space wrap align="end">
          <div>
            <Typography.Text type="secondary">起日</Typography.Text>
            <Input
              type="date"
              value={period.start}
              onChange={(e) => onPeriodChange({ ...period, start: e.target.value })}
            />
          </div>
          <div>
            <Typography.Text type="secondary">迄日</Typography.Text>
            <Input
              type="date"
              value={period.end}
              onChange={(e) => onPeriodChange({ ...period, end: e.target.value })}
            />
          </div>
          <Select
            mode="multiple"
            allowClear
            showSearch
            style={{ minWidth: 260 }}
            placeholder="全部職缺"
            value={selectedJobIds}
            onChange={(values: number[]) => onJobsChange(values)}
            optionFilterProp="label"
            options={jobs.map((j) => ({ label: j.title, value: j.id }))}
            maxTagCount="responsive"
          />
        </Space>

        {periodError && <Typography.Text type="danger">{periodError}</Typography.Text>}

        {report && !periodError && (
          <>
            <Row gutter={[16, 16]}>
              {SUMMARY_LABELS.map(({ key, label }) => (
                <Col xs={12} xl={6} key={key}>
                  <Card size="small">
                    <Statistic title={label} value={report.summary[key]} />
                    <Typography.Text type="secondary">{diffText(report.summary[key], report.previous_summary[key])}</Typography.Text>
                  </Card>
                </Col>
              ))}
            </Row>

            <Card size="small" title="漏斗（同一批收到的履歷，各階段曾到達的人數）">
              <Space direction="vertical" size={8} style={{ width: '100%' }}>
                {stages.map((s) => (
                  <div key={s.label} style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                    <div style={{ width: 120 }}>{s.label}</div>
                    <div style={{ flex: 1, background: 'rgba(127,127,127,0.15)', borderRadius: 6, height: 22 }}>
                      <div
                        style={{
                          width: `${(s.value / maxStage) * 100}%`,
                          minWidth: s.value > 0 ? 4 : 0,
                          height: '100%',
                          borderRadius: 6,
                          background: 'var(--tl-primary, #0F3B8C)',
                        }}
                      />
                    </div>
                    <div style={{ width: 60, textAlign: 'right' }}>{s.value}</div>
                    <div style={{ width: 140, color: 'var(--ant-color-text-secondary)' }}>
                      {s.rateLabel ? `${s.rateLabel} ${formatRate(s.rate)}` : ''}
                    </div>
                  </div>
                ))}
              </Space>
            </Card>

            <Card size="small" title="各職缺比較">
              <Table<FunnelRow>
                rowKey="job_id"
                size="small"
                pagination={false}
                columns={compareColumns}
                dataSource={[...report.funnel.by_job, ...totalRow]}
                locale={{ emptyText: '期間內沒有資料' }}
              />
            </Card>

            <Row gutter={[16, 16]}>
              <Col xs={24} xl={12}>
                <LabelTable title="封存數（依原因）" head="封存原因" rows={report.archive_reasons} />
              </Col>
              <Col xs={24} xl={12}>
                <LabelTable title="各狀態人數" head="狀態" rows={report.status_counts} />
              </Col>
            </Row>
          </>
        )}
      </Space>
    </Card>
  );
}
