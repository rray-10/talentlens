// 收件趨勢：期間（近四週／近半年／近一年／自訂）、職缺（全部或單一）、比較（關閉／去年同期／自訂起日）。
// 本期實線、比較期虛線；同一個提示框顯示兩期各自的日期與收件數。尚未結束的週或月標記「統計中」，沒有資料的點留空。
import { useEffect, useId, useRef, useState } from 'react';
import { Card, Input, Select, Space, Typography } from 'antd';
import type { Bucket, CompareMode, Granularity, TrendPreset } from './trend';
import type { DateRange, JobOption } from './types';

export interface TrendControls {
  preset: TrendPreset;
  custom: DateRange;
  jobId: number | null;
  compareMode: CompareMode;
  compareStart: string;
}

export interface TrendChartProps {
  controls: TrendControls;
  onControlsChange: (patch: Partial<TrendControls>) => void;
  jobs: JobOption[];
  current: Bucket[];
  compare: Bucket[] | null;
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
  const { controls, onControlsChange, jobs, current, compare, granularity, compareText, mockNotice, error } = props;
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

  const columns = Math.max(1, current.length);
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const colW = plotW / columns;
  const values = [...current, ...(compare ?? [])].map((b) => b.count ?? 0);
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

  const activeCurrent = active !== null ? current[active] : undefined;
  const activeCompare = active !== null && compare ? compare[active] : undefined;
  const tipLines = [
    activeCurrent && `本期 ${rangeText(activeCurrent, granularity)}${activeCurrent.current ? '（統計中）' : ''}：${activeCurrent.count ?? '—'} 筆`,
    activeCompare && `比較 ${rangeText(activeCompare, granularity)}：${activeCompare.count ?? '—'} 筆`,
  ].filter(Boolean) as string[];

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
              <Select
                allowClear
                showSearch
                optionFilterProp="label"
                style={{ width: 220 }}
                placeholder="全部職缺"
                value={controls.jobId ?? undefined}
                onChange={(v: number | undefined) => onControlsChange({ jobId: v ?? null })}
                options={jobs.map((j) => ({ label: j.title, value: j.id }))}
              />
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

            {/* 本期：淡面積漸層＋實線 */}
            <path
              d={`${pathOf(current)} L${xOf(current.length - 1)},${PAD.top + plotH} L${xOf(0)},${PAD.top + plotH} Z`}
              fill={`url(#${gradientId})`}
            />
            <path d={pathOf(current)} fill="none" strokeWidth={1.5} strokeLinejoin="round" style={{ stroke: 'var(--tl-chart-line)' }} />
            {/* 對比期間：虛線 */}
            {compare && (
              <path d={pathOf(compare)} fill="none" strokeWidth={1.25} strokeDasharray="5 4" style={{ stroke: 'var(--tl-muted)' }} />
            )}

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
                {b.count !== null && (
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
                {b.current && (
                  <text x={xOf(i)} y={PAD.top + plotH + 34} textAnchor="middle" fontSize={FONT} style={{ fill: 'var(--tl-chart-current)' }}>統計中</text>
                )}
              </g>
            ))}

            {activeCurrent && tipLines.length > 0 && (
              <g pointerEvents="none">
                {(() => {
                  const x = xOf(active ?? 0);
                  const w = 210;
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
