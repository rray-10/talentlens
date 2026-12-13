// P04 轉介：這份不符合的履歷建議轉介到其他職缺；聯繫紀錄僅人資可見。轉介操作尚未開放。
import { Button, Table, Tag, Typography } from 'antd';
import type { ReferralItem } from '../../api/resumes';
import { formatDateTime } from '../../lib/format';

const STATUS_COLOR: Record<ReferralItem['status'], string> = {
  未回覆: 'default',
  求職者婉拒: 'red',
  求職者同意: 'green',
};

export function ReferralCard({ referrals, canEdit, eligible }: { referrals: ReferralItem[]; canEdit: boolean; eligible: boolean }) {
  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
        <Typography.Text type="secondary">只有不符合的履歷可以轉介，且只列必要條件全部通過的職缺。</Typography.Text>
        {canEdit ? (
          <Button size="small" disabled title="轉介功能開發中" >
            申請轉介
          </Button>
        ) : null}
      </div>
      {!eligible && referrals.length === 0 ? (
        <Typography.Text type="secondary">此履歷目前不符合轉介條件</Typography.Text>
      ) : null}
      {referrals.length > 0 ? (
        <Table<ReferralItem>
          size="small"
          pagination={false}
          dataSource={referrals}
          rowKey="id"
          columns={[
            { title: '目標職缺', dataIndex: 'target_job' },
            {
              title: '狀態',
              dataIndex: 'status',
              render: (v: ReferralItem['status']) => <Tag color={STATUS_COLOR[v]}>{v}</Tag>,
            },
            {
              title: '轉介成立',
              dataIndex: 'converted_at',
              render: (v: string | null) => (v === null ? '—' : formatDateTime(v)),
            },
            {
              title: '最近聯繫',
              key: 'last',
              render: (_, row) => {
                const last = row.contacts[0];
                return last === undefined ? '—' : `${formatDateTime(last.contacted_at)} ${last.channel}・${last.result}`;
              },
            },
          ]}
        />
      ) : null}
    </>
  );
}
