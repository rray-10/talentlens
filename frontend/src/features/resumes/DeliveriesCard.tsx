// P04 投遞紀錄：每次投遞一列；「檢視」開啟抽屜看該封信的內文與附件，避免多筆投遞時展開過長。
// 追問信不算投遞，列在下方，同樣用抽屜檢視。
import { Button, Drawer, Empty, Space, Table, Tag, Typography } from 'antd';
import { useState } from 'react';
import type { DeliveryItem, ResumeAttachment, ResumeEmail } from '../../api/resumes';
import { formatDateTime } from '../../lib/format';
import { AttachmentList, EmailBlock } from './SourceViewer';

export function DeliveriesCard({
  resumeId,
  deliveries,
  emails,
  attachments,
  onRead,
}: {
  resumeId: number;
  deliveries: DeliveryItem[];
  emails: ResumeEmail[];
  attachments: ResumeAttachment[];
  /** 開啟未讀信件時呼叫，後端標為已讀 */
  onRead: () => void;
}) {
  const [openEmailId, setOpenEmailId] = useState<number | null>(null);
  const openEmail = (emailId: number) => {
    setOpenEmailId(emailId);
    const email = emails.find((e) => e.id === emailId);
    if (email !== undefined && !email.is_read) {
      onRead();
    }
  };
  const opened = emails.find((e) => e.id === openEmailId) ?? null;
  const openedAttachments = attachments.filter((a) => a.email_id === openEmailId);
  const followUps = emails.filter((e) => e.kind === '追問');

  return (
    <>
      {deliveries.length === 0 ? (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="沒有投遞紀錄" />
      ) : (
        <Table<DeliveryItem>
          size="small"
          pagination={false}
          rowKey="id"
          dataSource={deliveries}
          columns={[
            { title: '平台／管道', dataIndex: 'platform', width: 120 },
            { title: '投遞時間', dataIndex: 'applied_at', width: 160, render: (v: string | null) => (v === null ? '—' : formatDateTime(v)) },
            { title: '收信時間', dataIndex: 'received_at', width: 160, render: (v: string) => formatDateTime(v) },
            {
              title: '附件',
              key: 'attachments',
              width: 80,
              render: (_, d) => {
                const count = attachments.filter((a) => a.email_id === d.email_id).length;
                return count === 0 ? '—' : `${count} 份`;
              },
            },
            {
              title: '',
              key: 'action',
              width: 110,
              render: (_, d) => (
                <Button size="small" onClick={() => openEmail(d.email_id)}>
                  檢視信件
                </Button>
              ),
            },
          ]}
        />
      )}

      {followUps.length > 0 ? (
        <div style={{ marginTop: 16 }}>
          <Typography.Text type="secondary">後續來信（追問，不算投遞）</Typography.Text>
          <Space direction="vertical" size={6} style={{ width: '100%', marginTop: 6 }}>
            {followUps.map((e) => (
              <div key={e.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span>
                  {formatDateTime(e.received_at)}　{e.subject ?? '（無主旨）'}
                  {!e.is_read ? <Tag color="red" style={{ marginLeft: 8 }}>新</Tag> : null}
                </span>
                <Button size="small" onClick={() => openEmail(e.id)}>
                  檢視信件
                </Button>
              </div>
            ))}
          </Space>
        </div>
      ) : null}

      <Drawer
        title={opened === null ? '' : opened.kind === '追問' ? '追問信件' : '應徵信件'}
        open={opened !== null}
        onClose={() => setOpenEmailId(null)}
        width={560}
        destroyOnHidden
      >
        {opened !== null ? (
          <Space direction="vertical" size={24} style={{ width: '100%' }}>
            <EmailBlock email={opened} />
            <div>
              <Typography.Text strong>附件</Typography.Text>
              <div style={{ marginTop: 8 }}>
                <AttachmentList resumeId={resumeId} attachments={openedAttachments} />
              </div>
            </div>
          </Space>
        ) : null}
      </Drawer>
    </>
  );
}
