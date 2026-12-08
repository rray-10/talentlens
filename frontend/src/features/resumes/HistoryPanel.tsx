// P04 紀錄：狀態變更紀錄（含建立、封存、還原）與轉寄紀錄，皆新到舊
import { Table, Tag, Typography } from 'antd';
import type { ForwardEntry, StatusHistoryEntry } from '../../api/resumes';
import { formatDateTime } from '../../lib/format';

function changeText(entry: StatusHistoryEntry): string {
  switch (entry.event) {
    case '建立':
      return `建立（${entry.new_status}）`;
    case '狀態變更':
      return `${entry.old_status ?? '—'} → ${entry.new_status}`;
    case '封存':
      return `封存（${entry.note ?? '—'}）`;
    case '還原':
      return `還原（狀態：${entry.new_status}）`;
  }
}

export function HistoryPanel({
  history,
  forwards,
}: {
  history: StatusHistoryEntry[];
  forwards: ForwardEntry[];
}) {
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
        style={{ marginBottom: 24 }}
      />
      <Typography.Title level={5}>轉寄紀錄</Typography.Title>
      <Table<ForwardEntry>
        size="small"
        pagination={false}
        rowKey={(entry) => `${entry.sent_at}-${entry.recipient}`}
        dataSource={forwards}
        locale={{ emptyText: '尚未轉寄' }}
        columns={[
          { key: 'time', title: '時間', width: 170, render: (_, f) => formatDateTime(f.sent_at) },
          { key: 'recipient', title: '收件人', width: 140, render: (_, f) => f.recipient },
          {
            key: 'result',
            title: '寄送結果',
            render: (_, f) =>
              f.result === '成功' ? (
                <Tag color="success">成功</Tag>
              ) : (
                <span>
                  <Tag color="error">失敗</Tag>
                  {f.error_message}
                </span>
              ),
          },
          { key: 'sender', title: '操作人', width: 140, render: (_, f) => f.sender },
        ]}
      />
    </div>
  );
}
