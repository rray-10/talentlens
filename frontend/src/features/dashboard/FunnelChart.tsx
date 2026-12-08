// 置中漏斗：每一層的寬度依人數占「收到履歷」的比例，左側為階段與人數，右側為轉換率。
import { Typography } from 'antd';
import { formatRate } from './period';
import type { FunnelRow } from './types';

export type FunnelCounts = Pick<FunnelRow, 'received' | 'forwarded' | 'interview' | 'hired' | 'rates'>;

interface Stage {
  label: string;
  value: number;
  rateLabel: string;
  rate: number | null;
}

export function FunnelChart({ title, counts }: { title: string; counts: FunnelCounts }) {
  const stages: Stage[] = [
    { label: '收到履歷', value: counts.received, rateLabel: '', rate: null },
    { label: '成功轉寄主管', value: counts.forwarded, rateLabel: '轉寄率', rate: counts.rates.forwarded },
    { label: '面試中', value: counts.interview, rateLabel: '面試率', rate: counts.rates.interview },
    { label: '已錄取', value: counts.hired, rateLabel: '錄用率', rate: counts.rates.hired },
  ];
  const base = Math.max(1, counts.received);

  return (
    <div style={{ minWidth: 0 }}>
      <Typography.Text strong>{title}</Typography.Text>
      <div style={{ display: 'grid', gap: 10, marginTop: 12 }}>
        {stages.map((s) => (
          <div key={s.label} style={{ display: 'grid', gridTemplateColumns: '132px minmax(0, 1fr) 128px', alignItems: 'center', gap: 12 }}>
            <div style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
              <div>{s.label}</div>
              <Typography.Text strong>{s.value} 筆</Typography.Text>
            </div>
            <div
              role="img"
              aria-label={`${s.label} ${s.value} 筆`}
              style={{ display: 'flex', justifyContent: 'center', minWidth: 0 }}
            >
              <div
                style={{
                  width: `${(s.value / base) * 100}%`,
                  minWidth: s.value > 0 ? 8 : 0,
                  height: 40,
                  borderRadius: 6,
                  background: 'var(--tl-chart-line)',
                  opacity: 0.9,
                }}
              />
            </div>
            <div style={{ color: 'var(--tl-muted)', whiteSpace: 'nowrap' }}>
              {s.rateLabel ? `${s.rateLabel} ${formatRate(s.rate)}` : ' '}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
