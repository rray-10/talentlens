// P04 媒合結果：每個條件的判定、理由與引用的履歷段落；不扣分、不淘汰的提醒列在下方
import { Table, Tag, Typography } from 'antd';
import type { MatchResultItem, ReminderItem } from '../../api/resumes';

const VERDICT_COLOR: Record<MatchResultItem['verdict'], string> = { 符合: 'green', 不符合: 'red', 待確認: 'gold' };

export function MatchResultsCard({
  results,
  reminders,
}: {
  results: MatchResultItem[];
  reminders: ReminderItem[];
}) {
  return (
    <>
      {results.length === 0 ? (
        <Typography.Text type="secondary">尚未判定（條件判定尚未執行，或職缺沒有條件）</Typography.Text>
      ) : (
        <Table<MatchResultItem>
          size="small"
          pagination={false}
          dataSource={results}
          rowKey={(row) => `${row.type}-${row.kind}-${row.condition}`}
          columns={[
            { title: '類型', dataIndex: 'type', width: 70 },
            { title: '條件', dataIndex: 'condition' },
            {
              title: '判定',
              dataIndex: 'verdict',
              width: 110,
              render: (v: MatchResultItem['verdict'], row) => (
                <>
                  <Tag color={VERDICT_COLOR[v]}>{v}</Tag>
                  {row.is_manual ? <Tag>人工審核</Tag> : null}
                </>
              ),
            },
            { title: '理由', dataIndex: 'reason' },
            {
              title: '引用段落',
              dataIndex: 'evidence',
              render: (v: string | null) => v ?? '—',
            },
          ]}
        />
      )}
      {reminders.length > 0 ? (
        <div style={{ marginTop: 12 }}>
          <Typography.Text type="secondary">提醒（只標示，不扣分、不淘汰）：</Typography.Text>
          <div style={{ marginTop: 6 }}>
            {reminders.map((x) => (
              <Tag key={x.kind} color="default" title={x.evidence ?? undefined}>
                {x.kind}：{x.detail}
              </Tag>
            ))}
          </div>
        </div>
      ) : null}
    </>
  );
}
