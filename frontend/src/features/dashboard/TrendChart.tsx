// 收件趨勢：期間（近四週／近半年／近一年／自訂）、職缺（全部或單一）、比較（關閉／去年同期／自訂起日）。
// 本期實線、比較期虛線；同一個提示框顯示兩期各自的日期與收件數。尚未結束的週或月標記「統計中」，沒有資料的點留空。
import { useEffect, useId, useRef, useState } from 'react';
import { Button, Card, Input, Select, Space, Typography } from 'antd';
import type { Bucket, CompareMode, Granularity, TrendPreset } from './trend';
import type { DateRange, JobOption } from './types';

export interface TrendControls {
  preset: TrendPreset;
  custom: DateRange;
  jobIds: number[];
  compareMode: CompareMode;
  compareStart: string;
}

export interface TrendSeries {
  key: string;
  label: string;
  color: string; // CSS 顏色，例如 var(--tl-series-0)
  current: Bucket[];
  compare: Bucket[] | null;
}

export interface TrendChartProps {
  controls: TrendControls;
  onControlsChange: (patch: Partial<TrendControls>) => void;
  jobs: JobOption[];
  /** 每條線：未選職缺或單一職缺時只有一條（總計）；多選時每個職缺一條 */
  series: TrendSeries[];
  granularity: Granularity;
  /** 比較期的實際起迄日文字，例如「2025/11/30–2025/12/06」 */
  compareText: string | null;
  /** 有示意資料時顯示的說明；null 代表全部為真資料 */
  mockNotice: string | null;
  error?: boolean;
}

const H = 250;
const PAD = { left: 44, right: 16, top: 26, bottom: 56 };
const FONT = 12;
const TICKS = 4;

const PRESET_OPTIONS = [
  { label: '近四週', value: 'weeks4' },
  { label: '近半年', value: 'half' },
  { label: '近一年', value: 'year' },
  { label: '自訂', value: 'custom' },
];
const COMPARE_OPTIONS = [
  { label: '關閉', value: 'off' },
  { label: '去年同期', value: 'lastYear' },
  { label: '自訂起日', value: 'custom' },
];

function niceMax(value: number): number {
  if (value <= 4) return 4;
  const step = Math.pow(10, Math.floor(Math.log10(value)));
  return Math.ceil(value / step) * step;
}

const short = (iso: string) => iso.slice(5).replace('-', '/');
const monthLabel = (iso: string) => iso.slice(0, 7).replace('-', '/');
const rangeText = (b: Bucket | Pick<Bucket, 'start' | 'end'>, granularity: Granularity) =>
  granularity === 'month' ? monthLabel(b.start) : `${short(b.start)}–${short(b.end)}`;

export function TrendChart(props: TrendChartProps) {
  const { controls, onControlsChange, jobs, series, granularity, compareText, mockNotice, error } = props;
  const primary = series[0];
  const current = primary?.current ?? [];
  const single = series.length <= 1;
  const gradientId = useId();
  const [active, setActive] = useState<number | null>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(640);
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return undefined;
    const update = () => setW(Math.max(320, Math.floor(el.getBoundingClientRect().width)));
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  /** 比對期間的分桶（與本期等長、同一索引對齊），X 軸下方顯示對應日期 */
  const compareAxis = primary?.compare ?? null;

  const columns = Math.max(1, current.length);
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const colW = plotW / columns;
  const values = series.flatMap((sr) => [...sr.current, ...(sr.compare ?? [])]).map((b) => b.count ?? 0);
  const yMax = niceMax(Math.max(0, ...values));
  const xOf = (i: number) => PAD.left + colW * (i + 0.5);
  const yOf = (count: number) => PAD.top + plotH * (1 - count / yMax);

  /** 依序畫線段；null 會切斷線條（留空） */
  const pathOf = (buckets: Bucket[]) => {
    let d = '';
    let pen = false;
    buckets.forEach((b, i) => {
      if (b.count === null) {
        pen = false;
        return;
      }
      d += `${pen ? 'L' : 'M'}${xOf(i)},${yOf(b.count)} `;
      pen = true;
    });
    return d.trim();
  };

  const activeBucket = active !== null ? current[active] : undefined;
  const tipLines: string[] = [];
  if (active !== null) {
    series.forEach((sr) => {
      const b = sr.current[active];
      if (b) tipLines.push(`${sr.label}：${b.count ?? '—'} 筆`);
    });
    if (activeBucket) tipLines.unshift(`本期 ${rangeText(activeBucket, granularity)}${activeBucket.current ? '（統計中）' : ''}`);
    series.forEach((sr) => {
      const b = sr.compare?.[active];
      if (b) tipLines.push(`${sr.label} 比較期：${b.count ?? '—'} 筆`);
    });
  }

  return (
    <Card
      title="收件趨勢"
      styles={{ body: { background: 'var(--tl-chart-panel)', borderRadius: 12 } }}
    >
      <Space direction="vertical" size={12} style={{ width: '100%' }}>
        <Space wrap size={[12, 8]} align="end">
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 13 }}>期間</Typography.Text>
            <div>
              <Select
                style={{ width: 140 }}
                value={controls.preset}
                options={PRESET_OPTIONS}
                onChange={(preset: TrendPreset) => onControlsChange({ preset })}
              />
            </div>
          </div>
          {controls.preset === 'custom' && (
            <div>
              <Typography.Text type="secondary" style={{ fontSize: 13 }}>起迄</Typography.Text>
              <div>
                <Space.Compact>
                <Input
                  type="date"
                  aria-label="自訂起日"
                  value={controls.custom.start}
                  onChange={(e) => onControlsChange({ custom: { ...controls.custom, start: e.target.value } })}
                />
                <Input
                  type="date"
                  aria-label="自訂迄日"
                  value={controls.custom.end}
                  onChange={(e) => onControlsChange({ custom: { ...controls.custom, end: e.target.value } })}
                />
              </Space.Compact>
              </div>
            </div>
          )}
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 13 }}>對比期間</Typography.Text>
            <div>
              <Select
                style={{ width: 150 }}
                value={controls.compareMode}
                options={COMPARE_OPTIONS}
                onChange={(compareMode: CompareMode) => onControlsChange({ compareMode })}
              />
            </div>
          </div>
          {controls.compareMode === 'custom' && (
            <div>
              <Typography.Text type="secondary" style={{ fontSize: 13 }}>對比起日</Typography.Text>
              <div>
                <Input
                  type="date"
                  aria-label="對比起日"
                  value={controls.compareStart}
                  onChange={(e) => e.target.value && onControlsChange({ compareStart: e.target.value })}
                />
              </div>
            </div>
          )}
          <div>
            <Typography.Text type="secondary" style={{ fontSize: 13 }}>職缺</Typography.Text>
            <div>
              <Space.Compact>
                <Select
                  mode="multiple"
                  showSearch
                  optionFilterProp="label"
                  style={{ minWidth: 240 }}
                  placeholder="全部職缺（總計）"
                  value={controls.jobIds}
                  onChange={(values: number[]) => onControlsChange({ jobIds: values })}
                  options={jobs.map((j) => ({ label: j.title, value: j.id }))}
                  maxTagCount={2}
                  maxTagPlaceholder={(omitted) => `+${omitted.length}`}
                />
                <Button onClick={() => onControlsChange({ jobIds: [] })} disabled={controls.jobIds.length === 0}>
                  清除
                </Button>
              </Space.Compact>
            </div>
          </div>
        </Space>

        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          單位：履歷數（筆）；{granularity === 'week' ? '按週' : '按月'}
          {compareText && `；對比期間：${compareText}（與本期等長）`}
        </Typography.Text>
        {mockNotice && (
          <Typography.Text type="warning" style={{ fontSize: 12 }}>{mockNotice}</Typography.Text>
        )}
        {error && <Typography.Text type="danger">趨勢資料讀取失敗</Typography.Text>}

        {!single && (
          <Space size={16} wrap>
            {series.map((sr) => (
              <Space key={sr.key} size={6}>
                <span aria-hidden="true" style={{ display: 'inline-block', width: 14, height: 3, borderRadius: 2, background: sr.color }} />
                <Typography.Text style={{ fontSize: 13 }}>{sr.label}</Typography.Text>
              </Space>
            ))}
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>實線為本期，虛線為比較期</Typography.Text>
          </Space>
        )}
        <div ref={wrapRef} style={{ width: '100%' }}>
          <svg
            viewBox={`0 0 ${W} ${H}`}
            width={W}
            height={H}
            role="img"
            aria-label={current.map((b) => `${rangeText(b, granularity)} ${b.count ?? '無資料'} 筆`).join('；')}
            style={{ display: 'block', overflow: 'visible' }}
            onPointerLeave={() => setActive(null)}
          >
            <defs>
              <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" style={{ stopColor: 'var(--tl-chart-line)', stopOpacity: 0.12 }} />
                <stop offset="100%" style={{ stopColor: 'var(--tl-chart-line)', stopOpacity: 0 }} />
              </linearGradient>
            </defs>

            {Array.from({ length: TICKS + 1 }, (_, k) => {
              const value = Math.round((yMax * k) / TICKS);
              const y = yOf(value);
              return (
                <g key={`grid-${k}`}>
                  <line x1={PAD.left} x2={W - PAD.right} y1={y} y2={y} style={{ stroke: 'var(--tl-chart-grid)' }} strokeDasharray={k === 0 ? undefined : '4 4'} />
                  <text x={PAD.left - 8} y={y + 4} textAnchor="end" fontSize={FONT} style={{ fill: 'var(--tl-muted)' }}>{value}</text>
                </g>
              );
            })}

            {/* 單一線：淡面積漸層＋實線；多線：每條一色，本期實線、比較期虛線 */}
            {single && (
              <path
                d={`${pathOf(current)} L${xOf(current.length - 1)},${PAD.top + plotH} L${xOf(0)},${PAD.top + plotH} Z`}
                fill={`url(#${gradientId})`}
              />
            )}
            {series.map((sr) => (
              <g key={`line-${sr.key}`} pointerEvents="none">
                {sr.compare && (
                  <path d={pathOf(sr.compare)} fill="none" strokeWidth={1.25} strokeDasharray="5 4" style={{ stroke: sr.color, opacity: single ? 1 : 0.7 }} />
                )}
                <path d={pathOf(sr.current)} fill="none" strokeWidth={single ? 1.5 : 2} strokeLinejoin="round" style={{ stroke: sr.color }} />
                {single && sr.compare?.map((b, i) =>
                  b.count === null ? null : (
                    <g key={`cmp-${b.start}-${i}`}>
                      <circle cx={xOf(i)} cy={yOf(b.count)} r={2.5} strokeWidth={1} style={{ fill: 'var(--tl-chart-panel)', stroke: 'var(--tl-muted)' }} />
                      <text x={xOf(i)} y={yOf(b.count) + 14} textAnchor="middle" fontSize={FONT - 1} style={{ fill: 'var(--tl-muted)' }}>{b.count}</text>
                    </g>
                  ),
                )}
                {!single && sr.current.map((b, i) =>
                  b.count === null ? null : (
                    <g key={`pt-${sr.key}-${i}`}>
                      <circle cx={xOf(i)} cy={yOf(b.count)} r={2.5} style={{ fill: sr.color }} />
                      <text x={xOf(i)} y={yOf(b.count) - 7} textAnchor="middle" fontSize={FONT - 1} style={{ fill: sr.color }}>{b.count}</text>
                    </g>
                  ),
                )}
              </g>
            ))}

            {current.map((b, i) => (
              <g
                key={`${b.start}-${i}`}
                onPointerEnter={() => setActive(i)}
                onClick={() => setActive(i)}
                tabIndex={0}
                onFocus={() => setActive(i)}
                onBlur={() => setActive(null)}
                aria-label={`${rangeText(b, granularity)}：${b.count ?? '無資料'} 筆`}
                style={{ cursor: 'pointer', outline: 'none' }}
              >
                <rect x={xOf(i) - colW / 2} y={PAD.top} width={colW} height={plotH} fill="transparent" />
                {single && b.count !== null && (
                  <>
                    <circle
                      cx={xOf(i)}
                      cy={yOf(b.count)}
                      r={b.current ? 3.5 : 3}
                      strokeWidth={1.25}
                      style={{
                        fill: b.current ? 'var(--tl-chart-current)' : 'var(--tl-chart-panel)',
                        stroke: b.current ? 'var(--tl-chart-current)' : 'var(--tl-chart-line)',
                      }}
                    />
                    <text x={xOf(i)} y={yOf(b.count) - 9} textAnchor="middle" fontSize={FONT} style={{ fill: 'var(--tl-text)' }}>{b.count}</text>
                  </>
                )}
                <text x={xOf(i)} y={PAD.top + plotH + 18} textAnchor="middle" fontSize={FONT} style={{ fill: b.current ? 'var(--tl-chart-current)' : 'var(--tl-muted)' }}>
                  {rangeText(b, granularity)}
                </text>
                {compareAxis?.[i] && (() => {
                  // 比較期：虛線圖示（與比較期折線同樣式）加上對應日期
                  const label = rangeText(compareAxis[i], granularity);
                  const half = (label.length * 6.2) / 2;
                  const yKey = PAD.top + plotH + 32;
                  return (
                    <g>
                      <line
                        x1={xOf(i) - half - 16}
                        x2={xOf(i) - half - 4}
                        y1={yKey}
                        y2={yKey}
                        strokeWidth={1.5}
                        strokeDasharray="4 3"
                        style={{ stroke: 'var(--tl-muted)' }}
                      />
                      <text x={xOf(i)} y={yKey + 4} textAnchor="middle" fontSize={FONT - 1} style={{ fill: 'var(--tl-muted)' }}>
                        {label}
                      </text>
                    </g>
                  );
                })()}
                {b.current && (
                  <text x={xOf(i)} y={PAD.top + plotH + 50} textAnchor="middle" fontSize={FONT} style={{ fill: 'var(--tl-chart-current)' }}>統計中</text>
                )}
              </g>
            ))}

            {activeBucket && tipLines.length > 0 && (
              <g pointerEvents="none">
                {(() => {
                  const x = xOf(active ?? 0);
                  const w = 240;
                  const h = 12 + tipLines.length * 18;
                  const left = Math.min(Math.max(PAD.left, x - w / 2), W - PAD.right - w);
                  return (
                    <>
                      <rect x={left} y={4} width={w} height={h} rx={6} style={{ fill: 'var(--tl-surface)', stroke: 'var(--tl-line)' }} />
                      {tipLines.map((line, k) => (
                        <text key={line} x={left + 10} y={4 + 18 + k * 18} fontSize={FONT} style={{ fill: 'var(--tl-text)' }}>{line}</text>
                      ))}
                    </>
                  );
                })()}
              </g>
            )}
          </svg>
        </div>
      </Space>
    </Card>
  );
}
