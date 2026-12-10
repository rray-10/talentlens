// P04 紀錄：狀態變更紀錄，新到舊（轉寄與封存紀錄已移除）
import { Table, Typography } from 'antd';
import type { StatusHistoryEntry } from '../../api/resumes';
import { formatDateTime } from '../../lib/format';

function changeText(entry: StatusHistoryEntry): string {
  switch (entry.event) {
    case '建立':
      return `建立（${entry.new_status}）`;
    case '狀態變更':
      return `${entry.old_status ?? '—'} → ${entry.new_status}`;
  }
}

export function HistoryPanel({ history }: { history: StatusHistoryEntry[] }) {
  return (
    <div>
      <Typography.Title level={5}>狀態變更紀錄</Typography.Title>
      <Table<StatusHistoryEntry>
        size="small"
        pagination={false}
        rowKey={(entry) => `${entry.changed_at}-${entry.event}-${entry.new_status}-${entry.old_status ?? ''}`}
        dataSource={history}
        locale={{ emptyText: '沒有紀錄' }}
        columns={[
          { key: 'time', title: '時間', width: 170, render: (_, e) => formatDateTime(e.changed_at) },
          { key: 'operator', title: '操作人', width: 140, render: (_, e) => e.operator ?? '系統' },
          { key: 'change', title: '變更內容', render: (_, e) => changeText(e) },
        ]}
      />
    </div>
  );
}
