// 職缺 × 渠道交叉分析（熱力矩陣）。列為職缺（已選或全部）、欄為履歷來源；指標可切換。
// 色彩只代表數值高低，不代表統計可信度。百分比模式固定 0%～100% 色階；履歷量模式依最大值計算。
import { useMemo, useState } from 'react';
import { Segmented, Typography } from 'antd';
import { formatRate } from './period';
import { InfoTip } from './InfoTip';
import { sortSources, sourceColor } from './sources';
import type { CrossCell, SourceRow } from './types';

type Metric = 'count' | 'matched' | 'interview' | 'hired';

const METRIC_OPTIONS: Array<{ label: string; value: Metric }> = [
  { label: '履歷量', value: 'count' },
  { label: '符合率', value: 'matched' },
  { label: '邀約成功率', value: 'interview' },
  { label: '錄取率', value: 'hired' },
];

const METRIC_NOTE: Record<Metric, string> = {
  count: '收到履歷數',
  matched: '符合 ÷ 收到履歷',
  interview: '已安排面試 ÷ 符合',
  hired: '已錄取 ÷ 已安排面試',
};

/** 各指標的分子與分母（與漏斗相同的定義） */
function parts(cell: CrossCell, metric: Metric): { num: number; den: number; rate: number | null } {
  if (metric === 'count') return { num: cell.received, den: cell.received, rate: null };
  if (metric === 'matched') return { num: cell.matched, den: cell.received, rate: cell.rates.matched };
  if (metric === 'interview') return { num: cell.interview, den: cell.matched, rate: cell.rates.interview };
  return { num: cell.hired, den: cell.interview, rate: cell.rates.hired };
}

function heatBackground(fraction: number | null): string {
  if (fraction === null) return 'var(--tl-table-stripe)';
  return `color-mix(in srgb, var(--tl-chart-line) ${Math.round(fraction * 100)}%, var(--tl-surface))`;
}

/** 未選職缺時只顯示渠道總計；選了職缺才列出對應職缺 */
export function CrossMatrix({ cells, sourceRows, selectedJobIds }: { cells: CrossCell[]; sourceRows: SourceRow[]; selectedJobIds: number[] }) {
  const [metric, setMetric] = useState<Metric>('matched');

  const jobRows = useMemo(() => {
    const map = new Map<string, { key: string; title: string; job_id: number | null }>();
    cells.forEach((c) => map.set(String(c.job_id ?? 'none'), { key: String(c.job_id ?? 'none'), title: c.title, job_id: c.job_id }));
    const selected = new Set(selectedJobIds);
    return [...map.values()]
      .filter((r) => r.job_id !== null && selected.has(r.job_id))
      .sort((a, b) => a.title.localeCompare(b.title, 'zh-Hant'));
  }, [cells, selectedJobIds]);

  const sources = useMemo(() => sortSources(sourceRows).map((r) => r.source), [sourceRows]);
  const lookup = useMemo(() => {
    const m = new Map<string, CrossCell>();
    cells.forEach((c) => m.set(`${c.job_id ?? 'none'}|${c.source}`, c));
    return m;
  }, [cells]);

  const maxCount = Math.max(1, ...cells.map((c) => c.received));
  const totalCellOf = (source: string): CrossCell | undefined => {
    const row = sourceRows.find((r) => r.source === source);
    if (!row) return undefined;
    return { ...row, job_id: null, title: '總計' } as CrossCell;
  };

  if (cells.length === 0) {
    return (
      <div>
        <Typography.Title level={3} style={{ margin: '0 0 12px', fontSize: 16, fontWeight: 600 }}>職缺 × 渠道交叉分析</Typography.Title>
        <Typography.Text type="secondary">期間內沒有資料</Typography.Text>
      </div>
    );
  }

  const cellStyle = { minWidth: 96, padding: '8px 10px', textAlign: 'right' as const, borderRadius: 6 };
  const renderCell = (cell: CrossCell | undefined, key: string) => {
    if (!cell) return <td key={key} style={cellStyle}>—</td>;
    const { num, den, rate } = parts(cell, metric);
    const fraction = metric === 'count' ? cell.received / maxCount : rate;
    const dark = fraction !== null && fraction > 0.55;
    const label = metric === 'count' ? `${cell.received}` : formatRate(rate);
    const title = `${cell.title}｜${cell.source}｜收到 ${cell.received}、符合 ${cell.matched}、已安排面試 ${cell.interview}、錄取 ${cell.hired}｜${METRIC_NOTE[metric]}`;
    return (
      <td key={key} title={title} style={{ ...cellStyle, background: heatBackground(fraction), color: dark ? '#fff' : 'var(--tl-text)' }}>
        <div className="tl-num" style={{ fontSize: 15, fontWeight: 600 }}>{label}</div>
        {metric !== 'count' && den > 0 && (
          <div className="tl-num" style={{ fontSize: 11, opacity: 0.85 }}>{num}／{den}</div>
        )}
      </td>
    );
  };

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 12 }}>
        <Typography.Title level={3} style={{ margin: 0, fontSize: 16, fontWeight: 600 }}>職缺 × 渠道交叉分析</Typography.Title>
        <InfoTip text="依已選職缺及來源渠道進行交叉統計。色彩深淺代表所選指標的數值高低，不代表樣本可信度。" />
        <Segmented options={METRIC_OPTIONS} value={metric} onChange={(v) => setMetric(v as Metric)} />
      </div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ borderCollapse: 'separate', borderSpacing: 4, fontSize: 13 }}>
          <thead>
            <tr>
              <th scope="col" style={{ position: 'sticky', left: 0, background: 'var(--tl-surface)', textAlign: 'left', padding: '4px 8px', minWidth: 140 }}>職缺</th>
              {sources.map((s) => (
                <th key={s} scope="col" style={{ padding: '4px 8px', textAlign: 'right', whiteSpace: 'nowrap' }}>
                  <span aria-hidden="true" style={{ display: 'inline-block', width: 8, height: 8, borderRadius: 2, background: sourceColor(s), marginRight: 6 }} />
                  {s}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {jobRows.length === 0 ? (
              // 未選職缺：預設顯示全部職缺的總計（每個渠道的合計）
              <tr className="tl-total-row">
                <th scope="row" style={{ position: 'sticky', left: 0, background: 'var(--tl-surface)', textAlign: 'left', padding: '4px 8px', fontWeight: 600 }}>
                  全部職缺（總計）
                </th>
                {sources.map((s) => renderCell(totalCellOf(s), `all-${s}`))}
              </tr>
            ) : (
              <>
                {jobRows.map((job) => (
                  <tr key={job.key}>
                    <th scope="row" style={{ position: 'sticky', left: 0, background: 'var(--tl-surface)', textAlign: 'left', padding: '4px 8px', fontWeight: 600 }}>
                      {job.title}
                    </th>
                    {sources.map((s) => renderCell(lookup.get(`${job.job_id ?? 'none'}|${s}`), `${job.key}-${s}`))}
                  </tr>
                ))}
                <tr className="tl-total-row">
                  <th scope="row" style={{ position: 'sticky', left: 0, background: 'var(--tl-surface)', textAlign: 'left', padding: '4px 8px', fontWeight: 600 }}>
                    渠道總計
                  </th>
                  {sources.map((s) => renderCell(totalCellOf(s), `total-${s}`))}
                </tr>
              </>
            )}
          </tbody>
        </table>
      </div>
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        目前指標：{METRIC_NOTE[metric]}；分母為零顯示「—」。
      </Typography.Text>
    </div>
  );
}
