// 置中漏斗：每一層寬度與顏色依人數；左側標示階段、人數與占「收到履歷」的百分比。
import { Typography } from 'antd';
import { formatRate } from './period';
import type { FunnelRow } from './types';

export type FunnelCounts = Pick<FunnelRow, 'received' | 'forwarded' | 'interview' | 'hired'>;

// 由淺到深（占主色的比例，其餘混入底色）
const SHADES = [35, 55, 78, 100];

export function FunnelChart({ title, counts }: { title: string; counts: FunnelCounts }) {
  const stages = [
    { label: '收到履歷', value: counts.received },
    { label: '成功轉寄主管', value: counts.forwarded },
    { label: '面試中', value: counts.interview },
    { label: '已錄取', value: counts.hired },
  ];
  const base = Math.max(1, counts.received);

  return (
    <div style={{ minWidth: 0 }}>
      <Typography.Text strong>{title}</Typography.Text>
      <div style={{ display: 'grid', gap: 10, marginTop: 12 }}>
        {stages.map((s, i) => {
          const pct = s.value / base;
          return (
            <div key={s.label} style={{ display: 'grid', gridTemplateColumns: '160px minmax(0, 1fr)', alignItems: 'center', gap: 12 }}>
              <div style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                <div>{s.label}</div>
                <Typography.Text strong>{s.value} 筆</Typography.Text>
                <Typography.Text type="secondary">（{formatRate(s.value === 0 && base === 0 ? null : pct)}）</Typography.Text>
              </div>
              <div role="img" aria-label={`${s.label} ${s.value} 筆`} style={{ display: 'flex', justifyContent: 'center', minWidth: 0 }}>
                <div
                  style={{
                    width: `${pct * 100}%`,
                    minWidth: s.value > 0 ? 8 : 0,
                    height: 40,
                    borderRadius: 6,
                    background: `color-mix(in srgb, var(--tl-chart-line) ${SHADES[i]}%, var(--tl-surface))`,
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
