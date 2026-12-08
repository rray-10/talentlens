// 近四週收件趨勢。預設「全部職缺總覽」，可多選職缺比較；只影響這張圖。
import { Card, Select, Space, Typography } from 'antd';
import type { JobOption, TrendWeek } from './types';

export interface TrendChartProps {
  weeks: TrendWeek[];
  jobs: JobOption[];
  selectedJobIds: number[];
  onChange: (jobIds: number[]) => void;
}

export function TrendChart({ weeks, jobs, selectedJobIds, onChange }: TrendChartProps) {
  const max = Math.max(1, ...weeks.map((w) => w.count));

  return (
    <Card
      title="近四週收件趨勢"
      extra={
        <Select
          mode="multiple"
          allowClear
          showSearch
          style={{ minWidth: 260 }}
          placeholder="全部職缺（總覽）"
          value={selectedJobIds}
          onChange={(values: number[]) => onChange(values)}
          optionFilterProp="label"
          options={jobs.map((j) => ({ label: j.title, value: j.id }))}
          maxTagCount="responsive"
        />
      }
    >
      <Space direction="vertical" size={8} style={{ width: '100%' }}>
        <Typography.Text type="secondary">
          {selectedJobIds.length === 0 ? '顯示：全部職缺總計' : `顯示：已選 ${selectedJobIds.length} 個職缺合計`}
        </Typography.Text>
        <div
          role="img"
          aria-label={weeks.map((w) => `${w.start} 至 ${w.end}：${w.count} 筆`).join('；')}
          style={{ display: 'flex', alignItems: 'flex-end', gap: 16, height: 180, padding: '8px 0' }}
        >
          {weeks.map((w) => (
            <div key={w.start} style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', height: '100%' }}>
              <Typography.Text strong>{w.count}</Typography.Text>
              <div style={{ flex: 1, width: '100%', display: 'flex', alignItems: 'flex-end' }}>
                <div
                  style={{
                    width: '100%',
                    height: `${(w.count / max) * 100}%`,
                    minHeight: 2,
                    borderRadius: 6,
                    background: w.current ? 'var(--tl-accent, #2EC4B6)' : 'var(--tl-primary, #0F3B8C)',
                  }}
                />
              </div>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {w.current ? '本週' : w.start.slice(5).replace('-', '/')}
              </Typography.Text>
            </div>
          ))}
        </div>
      </Space>
    </Card>
  );
}
