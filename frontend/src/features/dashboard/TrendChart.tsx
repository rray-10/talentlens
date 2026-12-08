// 近四週收件趨勢（折線圖）。未選職缺時顯示全部職缺總計（單線、有漸層面積）；
// 多選職缺時每個職缺各一條線並排比較。本週以底色帶與「本週」標籤區分，不與歷史週混淆。
import { useId } from 'react';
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

const W = 640;
const H = 240;
const PAD = { left: 44, right: 16, top: 28, bottom: 58 };
const TICKS = 4;

function niceMax(value: number): number {
  if (value <= 4) return 4;
  const step = Math.pow(10, Math.floor(Math.log10(value)));
  return Math.ceil(value / step) * step;
}

function dateLabel(iso: string): string {
  return iso.slice(5).replace('-', '/');
}

export function TrendChart({ series, jobs, selectedJobIds, onChange }: TrendChartProps) {
  const gradientId = useId();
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
        <Typography.Text type="secondary">
          {isTotal ? '顯示：全部職缺總計' : `顯示：${selectedJobIds.length} 個職缺，各自一條線`}
        </Typography.Text>

        {!isTotal && (
          <Space wrap size={[16, 4]}>
            {series.map((s, i) => (
              <Typography.Text key={s.key}>
                <span
                  aria-hidden="true"
                  style={{ display: 'inline-block', width: 12, height: 12, borderRadius: 3, background: seriesColor(i), marginRight: 6 }}
                />
                {s.label}
              </Typography.Text>
            ))}
          </Space>
        )}

        <svg
          viewBox={`0 0 ${W} ${H}`}
          width="100%"
          role="img"
          aria-label={series
            .map((s) => `${s.label}：` + s.weeks.map((w) => `${w.start} 至 ${w.end} ${w.count} 封`).join('；'))
            .join('。')}
          style={{ display: 'block', overflow: 'visible' }}
        >
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" style={{ stopColor: 'var(--tl-chart-line)', stopOpacity: 0.35 }} />
              <stop offset="100%" style={{ stopColor: 'var(--tl-chart-line)', stopOpacity: 0 }} />
            </linearGradient>
          </defs>

          {/* 本週底色帶 */}
          {weeks.map((w, i) =>
            w.current ? (
              <rect
                key={`band-${w.start}`}
                x={PAD.left + colW * i + 4}
                y={PAD.top - 12}
                width={colW - 8}
                height={plotH + 12}
                rx={8}
                style={{ fill: 'var(--tl-chart-current)', fillOpacity: 0.14 }}
              />
            ) : null,
          )}

          {/* 水平格線與刻度 */}
          {Array.from({ length: TICKS + 1 }, (_, k) => {
            const value = Math.round((yMax * k) / TICKS);
            const y = yOf(value);
            return (
              <g key={`grid-${k}`}>
                <line x1={PAD.left} x2={W - PAD.right} y1={y} y2={y} style={{ stroke: 'var(--tl-chart-grid)' }} strokeDasharray={k === 0 ? undefined : '4 4'} />
                <text x={PAD.left - 8} y={y + 4} textAnchor="end" fontSize={11} style={{ fill: 'var(--tl-muted)' }}>
                  {value}
                </text>
              </g>
            );
          })}

          {/* 總計模式：面積漸層 */}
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

          {/* 折線 */}
          {series.map((s, si) => {
            const color = isTotal ? 'var(--tl-chart-line)' : seriesColor(si);
            const d = s.weeks.map((w, i) => `${i === 0 ? 'M' : 'L'}${xOf(i)},${yOf(w.count)}`).join(' ');
            return (
              <g key={s.key}>
                <path d={d} fill="none" strokeWidth={3} strokeLinejoin="round" strokeLinecap="round" style={{ stroke: color }} />
                {s.weeks.map((w, i) => {
                  const cx = xOf(i);
                  const cy = yOf(w.count);
                  return (
                    <g key={w.start}>
                      <circle
                        cx={cx}
                        cy={cy}
                        r={w.current ? 6 : 4.5}
                        strokeWidth={2}
                        style={{
                          fill: w.current ? 'var(--tl-chart-current)' : 'var(--tl-chart-panel)',
                          stroke: w.current ? 'var(--tl-chart-current)' : color,
                        }}
                      />
                      <text x={cx} y={cy - 12} textAnchor="middle" fontSize={12} fontWeight={700} style={{ fill: 'var(--tl-text)' }}>
                        {w.count}
                      </text>
                      {/* 滑鼠移上去顯示起訖日與件數（原生 tooltip） */}
                      <title>{`${w.start} ～ ${w.end}：${w.count} 封`}</title>
                    </g>
                  );
                })}
              </g>
            );
          })}

          {/* X 軸標籤 */}
          {weeks.map((w, i) => (
            <g key={`x-${w.start}`}>
              <text
                x={xOf(i)}
                y={PAD.top + plotH + 20}
                textAnchor="middle"
                fontSize={12}
                style={{ fill: w.current ? 'var(--tl-chart-current)' : 'var(--tl-muted)' }}
                fontWeight={w.current ? 700 : 400}
              >
                {`${dateLabel(w.start)}–${dateLabel(w.end)}`}
              </text>
              {w.current && (
                <text x={xOf(i)} y={PAD.top + plotH + 38} textAnchor="middle" fontSize={12} fontWeight={700} style={{ fill: 'var(--tl-chart-current)' }}>
                  （本週）
                </text>
              )}
            </g>
          ))}
        </svg>
      </Space>
    </Card>
  );
}
