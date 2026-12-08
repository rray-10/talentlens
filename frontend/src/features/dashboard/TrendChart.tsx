// 近四週收件趨勢（折線圖）。未選職缺時顯示全部職缺總計（單線、淡面積漸層）；
// 多選職缺時每個職缺各一條線。本週連線為虛線並標示「本週・統計中」；完成週為實線。
// Tooltip：滑鼠移入或觸控點選顯示日期區間、職缺與收件數（單位：筆）。
import { useEffect, useId, useRef, useState } from 'react';
import { Button, Card, Select, Space, Typography } from 'antd';
import type { JobOption, TrendWeek } from './types';

export interface TrendSeries {
  key: string;
  label: string;
  weeks: TrendWeek[];
}

export interface TrendChartProps {
  /** 未選職缺時為單一「全部職缺總計」；多選時每個職缺一條 */
  series: TrendSeries[];
  jobs: JobOption[];
  selectedJobIds: number[];
  onChange: (jobIds: number[]) => void;
}

const H = 250;
const PAD = { left: 44, right: 16, top: 26, bottom: 50 };
const FONT = 12;
const TICKS = 4;

function niceMax(value: number): number {
  if (value <= 4) return 4;
  const step = Math.pow(10, Math.floor(Math.log10(value)));
  return Math.ceil(value / step) * step;
}

function dateLabel(iso: string): string {
  return iso.slice(5).replace('-', '/');
}

interface Active {
  seriesIndex: number;
  weekIndex: number;
}

export function TrendChart({ series, jobs, selectedJobIds, onChange }: TrendChartProps) {
  const gradientId = useId();
  const [active, setActive] = useState<Active | null>(null);
  // 依容器實際寬度繪圖：字級即實際像素，不會隨寬度等比放大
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
  const isTotal = selectedJobIds.length === 0;
  const weeks = series[0]?.weeks ?? [];
  const columns = Math.max(1, weeks.length);
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const colW = plotW / columns;
  const yMax = niceMax(Math.max(0, ...series.flatMap((s) => s.weeks.map((w) => w.count))));
  const xOf = (i: number) => PAD.left + colW * (i + 0.5);
  const yOf = (count: number) => PAD.top + plotH * (1 - count / yMax);
  const seriesColor = (i: number) => `var(--tl-series-${i % 6})`;

  return (
    <Card
      title="近四週收件趨勢"
      extra={
        <Space.Compact>
          <Select
            mode="multiple"
            showSearch
            style={{ minWidth: 240 }}
            placeholder="全部職缺（總計）"
            value={selectedJobIds}
            onChange={(values: number[]) => onChange(values)}
            optionFilterProp="label"
            options={jobs.map((j) => ({ label: j.title, value: j.id }))}
            maxTagCount={2}
            maxTagPlaceholder={(omitted) => `+${omitted.length}`}
          />
          <Button onClick={() => onChange([])} disabled={isTotal}>
            清除
          </Button>
        </Space.Compact>
      }
      styles={{ body: { background: 'var(--tl-chart-panel)', borderRadius: 12 } }}
    >
      <Space direction="vertical" size={8} style={{ width: '100%' }}>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          單位：履歷數（筆）
        </Typography.Text>

        {!isTotal && (
          <Space wrap size={[16, 4]}>
            {series.map((s, i) => (
              <Typography.Text key={s.key} style={{ fontSize: 13 }}>
                <span
                  aria-hidden="true"
                  style={{ display: 'inline-block', width: 12, height: 3, borderRadius: 2, background: seriesColor(i), marginRight: 6, verticalAlign: 'middle' }}
                />
                {s.label}
              </Typography.Text>
            ))}
          </Space>
        )}

        <div ref={wrapRef} style={{ width: '100%' }}>
        <svg
          viewBox={`0 0 ${W} ${H}`}
          width={W}
          height={H}
          role="img"
          aria-label={series
            .map((s) => `${s.label}：` + s.weeks.map((w) => `${w.start} 至 ${w.end} ${w.count} 筆`).join('；'))
            .join('。')}
          style={{ display: 'block', overflow: 'visible' }}
          onPointerLeave={() => setActive(null)}
        >
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" style={{ stopColor: 'var(--tl-chart-line)', stopOpacity: 0.12 }} />
              <stop offset="100%" style={{ stopColor: 'var(--tl-chart-line)', stopOpacity: 0 }} />
            </linearGradient>
          </defs>

          {/* 水平格線與整數刻度（零基準） */}
          {Array.from({ length: TICKS + 1 }, (_, k) => {
            const value = Math.round((yMax * k) / TICKS);
            const y = yOf(value);
            return (
              <g key={`grid-${k}`}>
                <line x1={PAD.left} x2={W - PAD.right} y1={y} y2={y} style={{ stroke: 'var(--tl-chart-grid)' }} strokeDasharray={k === 0 ? undefined : '4 4'} />
                <text x={PAD.left - 8} y={y + 4} textAnchor="end" fontSize={FONT} style={{ fill: 'var(--tl-muted)' }}>
                  {value}
                </text>
              </g>
            );
          })}

          {/* 總計模式：淡面積漸層 */}
          {isTotal && series[0] && (
            <path
              d={[
                ...series[0].weeks.map((w, i) => `${i === 0 ? 'M' : 'L'}${xOf(i)},${yOf(w.count)}`),
                `L${xOf(series[0].weeks.length - 1)},${PAD.top + plotH}`,
                `L${xOf(0)},${PAD.top + plotH}`,
                'Z',
              ].join(' ')}
              fill={`url(#${gradientId})`}
            />
          )}

          {/* 折線：完成週實線；連到本週的最後一段虛線 */}
          {series.map((s, si) => {
            const color = isTotal ? 'var(--tl-chart-line)' : seriesColor(si);
            // 每個系列各自計算本週位置；載入中（空陣列）時不繪製
            if (s.weeks.length === 0) return null;
            const pts = s.weeks.map((w, i) => ({ x: xOf(i), y: yOf(w.count) }));
            const curIdx = s.weeks.findIndex((w) => w.current);
            const solidEnd = curIdx > 0 ? curIdx - 1 : pts.length - 1;
            const solid = pts.slice(0, solidEnd + 1).map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x},${p.y}`).join(' ');
            const dashed =
              curIdx > 0
                ? `M${pts[curIdx - 1].x},${pts[curIdx - 1].y} L${pts[curIdx].x},${pts[curIdx].y}`
                : '';
            return (
              <g key={s.key}>
                <path d={solid} fill="none" strokeWidth={1.25} strokeLinejoin="round" strokeLinecap="round" style={{ stroke: color }} />
                {dashed && (
                  <path d={dashed} fill="none" strokeWidth={1.25} strokeDasharray="4 3" strokeLinecap="round" style={{ stroke: color }} />
                )}
                {s.weeks.map((w, i) => {
                  const cx = xOf(i);
                  const cy = yOf(w.count);
                  const isActive = active?.seriesIndex === si && active?.weekIndex === i;
                  return (
                    <g
                      key={w.start}
                      onPointerEnter={() => setActive({ seriesIndex: si, weekIndex: i })}
                      onClick={() => setActive({ seriesIndex: si, weekIndex: i })}
                      tabIndex={0}
                      onFocus={() => setActive({ seriesIndex: si, weekIndex: i })}
                      onBlur={() => setActive(null)}
                      aria-label={`${dateLabel(w.start)}–${dateLabel(w.end)}：${w.count} 筆`}
                      style={{ cursor: 'pointer', outline: 'none' }}
                    >
                      {/* 放大的透明命中區，方便滑鼠與觸控 */}
                      <circle cx={cx} cy={cy} r={12} fill="transparent" />
                      <circle
                        cx={cx}
                        cy={cy}
                        r={w.current ? 3.5 : 3}
                        strokeWidth={1.25}
                        style={{
                          fill: w.current ? 'var(--tl-chart-current)' : 'var(--tl-chart-panel)',
                          stroke: w.current ? 'var(--tl-chart-current)' : color,
                        }}
                      />
                      <text x={cx} y={cy - 9} textAnchor="middle" fontSize={FONT} style={{ fill: 'var(--tl-text)' }}>
                        {w.count}
                      </text>
                      {isActive && (
                        <g pointerEvents="none">
                          <rect x={cx - 74} y={cy - 46} width={148} height={24} rx={6} style={{ fill: 'var(--tl-surface)', stroke: 'var(--tl-line)' }} />
                          <text x={cx} y={cy - 30} textAnchor="middle" fontSize={FONT} style={{ fill: 'var(--tl-text)' }}>
                            {`${isTotal ? '' : `${s.label}　`}${dateLabel(w.start)}–${dateLabel(w.end)}：${w.count} 筆`}
                          </text>
                        </g>
                      )}
                    </g>
                  );
                })}
              </g>
            );
          })}

          {/* X 軸標籤；本週加註「本週・統計中」 */}
          {weeks.map((w, i) => (
            <g key={`x-${w.start}`}>
              <text x={xOf(i)} y={PAD.top + plotH + 18} textAnchor="middle" fontSize={FONT} style={{ fill: w.current ? 'var(--tl-chart-current)' : 'var(--tl-muted)' }}>
                {`${dateLabel(w.start)}–${dateLabel(w.end)}`}
              </text>
              {w.current && (
                <text x={xOf(i)} y={PAD.top + plotH + 34} textAnchor="middle" fontSize={FONT} style={{ fill: 'var(--tl-chart-current)' }}>
                  本週・統計中
                </text>
              )}
            </g>
          ))}
        </svg>
        </div>
      </Space>
    </Card>
  );
}
