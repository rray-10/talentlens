// 週報統計：日期區間、摘要與前期比較、漏斗、各職缺比較表、封存原因與狀態。
// 預設區間為上一個完整週；職缺篩選會同時影響這一區的所有數字與之後的 PDF。
import { Info } from 'lucide-react';
import { Button, Card, Col, Input, Row, Select, Space, Statistic, Table, Tooltip, Typography } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { FunnelChart } from './FunnelChart';
import { formatRate } from './period';
import type { FunnelRow, JobOption, LabelCount, Period, SummaryCounts, WeeklyReport as Report } from './types';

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
  const text = d === 0 ? '±0' : d > 0 ? `+${d}` : `${d}`;
  return `上一期 ${previous}（${text}）`;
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
  const { report, period, periodError, jobs, selectedJobIds, onPeriodChange, onJobsChange } = props;

  const compareColumns: ColumnsType<FunnelRow> = [
    { title: '職缺', dataIndex: 'title', width: 200 },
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

  return (
    <Card
      title="週報統計"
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
          <div>
            <Typography.Text type="secondary">職缺</Typography.Text>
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

            <Card
              size="small"
              title={
                <Space size={6}>
                  漏斗
                  <Tooltip title="同一批在期間內收到的履歷，各階段曾到達的人數與占收到履歷的比例。">
                    <Info size={16} style={{ color: 'var(--tl-muted)' }} />
                  </Tooltip>
                </Space>
              }
            >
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
            </Card>

            <Card size="small" title="各職缺比較">
              <Table<FunnelRow>
                rowKey="job_id"
                size="small"
                pagination={false}
                columns={compareColumns}
                scroll={{ x: 'max-content' }}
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
