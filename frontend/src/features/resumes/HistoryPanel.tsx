// P04 紀錄：流程、配對、結案、轉介等歷程，新到舊
import { Table, Tag, Typography } from 'antd';
import type { StatusHistoryEntry } from '../../api/resumes';
import { formatDateTime } from '../../lib/format';

function changeText(entry: StatusHistoryEntry): string {
  switch (entry.event) {
    case '建立':
      return `建立（${entry.new_value ?? '—'}）`;
    case '流程變更':
      return `流程：${entry.old_value ?? '—'} → ${entry.new_value ?? '—'}`;
    case '指派':
      return entry.note ?? '指派職缺';
    default:
      return entry.note ?? entry.event;
  }
}

export function HistoryPanel({ history }: { history: StatusHistoryEntry[] }) {
  if (history.length === 0) {
    return <Typography.Text type="secondary">目前沒有紀錄</Typography.Text>;
  }
  return (
    <Table<StatusHistoryEntry>
      size="small"
      pagination={false}
      dataSource={history}
      rowKey={(entry) => `${entry.changed_at}-${entry.event}-${entry.new_value ?? ''}-${entry.old_value ?? ''}`}
      columns={[
        { title: '時間', dataIndex: 'changed_at', width: 160, render: (v: string) => formatDateTime(v) },
        { title: '操作人', dataIndex: 'operator', width: 100, render: (v: string | null) => v ?? '系統' },
        {
          title: '來源',
          dataIndex: 'source',
          width: 80,
          render: (v: StatusHistoryEntry['source']) => <Tag>{v}</Tag>,
        },
        { title: '內容', key: 'text', render: (_, entry) => changeText(entry) },
      ]}
    />
  );
}
