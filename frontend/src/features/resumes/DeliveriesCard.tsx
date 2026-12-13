// P04 投遞紀錄：同一人、同一職缺的每次投遞；最終版依投遞時間判定，其他版本只供比對
import { Table, Tag, Typography } from 'antd';
import type { DeliveryItem } from '../../api/resumes';
import { formatDateTime } from '../../lib/format';

export function DeliveriesCard({ deliveries }: { deliveries: DeliveryItem[] }) {
  if (deliveries.length === 0) {
    return <Typography.Text type="secondary">沒有投遞紀錄</Typography.Text>;
  }
  return (
    <>
      <Table<DeliveryItem>
        size="small"
        pagination={false}
        dataSource={deliveries}
        rowKey="id"
        columns={[
          { title: '平台／管道', dataIndex: 'platform', width: 120 },
          { title: '投遞時間', dataIndex: 'applied_at', width: 160, render: (v: string | null) => formatDateTime(v) },
          { title: '收信時間', dataIndex: 'received_at', width: 160, render: (v: string) => formatDateTime(v) },
          {
            title: '版本',
            dataIndex: 'is_latest',
            render: (v: boolean) => (v ? <Tag color="blue">最終版</Tag> : <Tag>較早版本（僅供比對）</Tag>),
          },
        ]}
      />
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        履歷內容以最終版為準；較早版本不會覆蓋最終版。
      </Typography.Text>
    </>
  );
}
