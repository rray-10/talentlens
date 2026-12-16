// 渠道招募成效的兩個元件：來源環圈圖（含下方筆數與百分比）、渠道轉換效率表。版面由 WeeklyReport 組合。
import { Table, Typography } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { formatRate } from './period';
import { InfoTip } from './InfoTip';
import { sortSources, sourceColor } from './sources';
import type { FunnelTotal, SourceRow } from './types';

const SIZE = 280;
const R = 108;
const STROKE = 36;
const C = 2 * Math.PI * R;

export function SourceDonut({ total, rows }: { total: FunnelTotal; rows: SourceRow[] }) {
  const ordered = sortSources(rows);
  const sum = ordered.reduce((acc, r) => acc + r.received, 0);
  if (sum === 0) {
    return <Typography.Text type="secondary">期間內沒有履歷</Typography.Text>;
  }
  let offset = 0;
  return (
    <div>
      <div style={{ position: 'relative', width: SIZE, height: SIZE, margin: '0 auto' }}>
        <svg width={SIZE} height={SIZE} viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label={`履歷來源分布，共 ${total.received} 筆`}>
          {ordered.map((row) => {
            const len = (row.received / sum) * C;
            const dash = `${len} ${C - len}`;
            const node = (
              <circle
                key={row.source}
                cx={SIZE / 2}
                cy={SIZE / 2}
                r={R}
                fill="none"
                strokeWidth={STROKE}
                strokeDasharray={dash}
                strokeDashoffset={-offset}
                transform={`rotate(-90 ${SIZE / 2} ${SIZE / 2})`}
                style={{ stroke: sourceColor(row.source) }}
              >
                <title>{`${row.source}：${row.received} 筆（${formatRate(row.received / sum)}）`}</title>
              </circle>
            );
            offset += len;
            return node;
          })}
        </svg>
        <div style={{ position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}>
          <span className="tl-num" style={{ fontSize: 34, fontWeight: 700, lineHeight: 1.1 }}>{total.received}</span>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>收到履歷</Typography.Text>
        </div>
      </div>
      <div style={{ marginTop: 12, display: 'grid', gap: 6 }}>
        {ordered.map((row) => (
          <div key={row.source} style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 13 }}>
            <span>
              <span aria-hidden="true" style={{ display: 'inline-block', width: 10, height: 10, borderRadius: 2, background: sourceColor(row.source), marginRight: 8 }} />
              {row.source}
            </span>
            <span className="tl-num">
              {row.received} 筆　{formatRate(row.received / sum)}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function RateCell({ numerator, denominator, rate }: { numerator: number; denominator: number; rate: number | null }) {
  return (
    <div className="tl-num" style={{ textAlign: 'right', lineHeight: 1.2 }}>
      <div style={{ fontSize: 15, fontWeight: 600 }} title={`${numerator}／${denominator}`}>{formatRate(rate)}</div>
    </div>
  );
}

export function ChannelTable({ total, rows }: { total: FunnelTotal; rows: SourceRow[] }) {
  const max = Math.max(1, ...rows.map((r) => r.received));
  const columns: ColumnsType<SourceRow> = [
    { title: '渠道', dataIndex: 'source', width: 130 },
    {
      title: '收到',
      dataIndex: 'received',
      width: 180,
      sorter: (a, b) => a.received - b.received,
      render: (value: number) => (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span className="tl-num" style={{ minWidth: 32, textAlign: 'right' }}>{value}</span>
          <div aria-hidden="true" style={{ height: 6, width: `${(value / max) * 100}%`, minWidth: value > 0 ? 4 : 0, borderRadius: 3, background: 'var(--tl-series-0)', opacity: 0.45 }} />
        </div>
      ),
    },
    { title: '符合', dataIndex: 'matched', width: 70, align: 'right', className: 'tl-num' },
    { title: '已安排面試', dataIndex: 'interview', width: 70, align: 'right', className: 'tl-num' },
    { title: '錄取', dataIndex: 'hired', width: 70, align: 'right', className: 'tl-num' },
    {
      title: <span>符合率<InfoTip text="符合履歷數 ÷ 收到履歷數 × 100%。例如收到 48 筆，其中 22 筆符合，符合率為 45.8%。（舉例，非即時數據）" /></span>,
      key: 'rm',
      width: 110,
      align: 'right',
      sorter: (a, b) => (a.rates.matched ?? -1) - (b.rates.matched ?? -1),
      defaultSortOrder: 'descend',
      render: (_, r) => <RateCell numerator={r.matched} denominator={r.received} rate={r.rates.matched} />,
    },
    {
      title: <span>邀約成功率<InfoTip text="達已安排面試階段履歷數 ÷ 符合履歷數 × 100%。狀態達到已安排面試即納入。例如 22 筆符合、4 筆面試，邀約成功率為 18.2%。（舉例，非即時數據）" /></span>,
      key: 'ri',
      width: 110,
      align: 'right',
      sorter: (a, b) => (a.rates.interview ?? -1) - (b.rates.interview ?? -1),
      render: (_, r) => <RateCell numerator={r.interview} denominator={r.matched} rate={r.rates.interview} />,
    },
    {
      title: <span>錄取率<InfoTip text="錄取履歷數 ÷ 達已安排面試階段履歷數 × 100%。例如 4 筆已安排面試、2 筆錄取，錄取率為 50%。（舉例，非即時數據）" /></span>,
      key: 'rh',
      width: 110,
      align: 'right',
      sorter: (a, b) => (a.rates.hired ?? -1) - (b.rates.hired ?? -1),
      render: (_, r) => <RateCell numerator={r.hired} denominator={r.interview} rate={r.rates.hired} />,
    },
  ];
  return (
    <Table<SourceRow>
      className="tl-report-table"
      rowKey="source"
      size="small"
      pagination={false}
      columns={columns}
      dataSource={rows}
      scroll={{ x: 'max-content' }}
      locale={{ emptyText: '期間內沒有資料' }}
      summary={() => (
        <Table.Summary.Row className="tl-total-row">
          <Table.Summary.Cell index={0}>總計</Table.Summary.Cell>
          <Table.Summary.Cell index={1} align="right" className="tl-num">{total.received}</Table.Summary.Cell>
          <Table.Summary.Cell index={2} align="right" className="tl-num">{total.matched}</Table.Summary.Cell>
          <Table.Summary.Cell index={3} align="right" className="tl-num">{total.interview}</Table.Summary.Cell>
          <Table.Summary.Cell index={4} align="right" className="tl-num">{total.hired}</Table.Summary.Cell>
          <Table.Summary.Cell index={5} align="right"><RateCell numerator={total.matched} denominator={total.received} rate={total.rates.matched} /></Table.Summary.Cell>
          <Table.Summary.Cell index={6} align="right"><RateCell numerator={total.interview} denominator={total.matched} rate={total.rates.interview} /></Table.Summary.Cell>
          <Table.Summary.Cell index={7} align="right"><RateCell numerator={total.hired} denominator={total.interview} rate={total.rates.hired} /></Table.Summary.Cell>
        </Table.Summary.Row>
      )}
    />
  );
}
