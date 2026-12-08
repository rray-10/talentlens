// P04 Source Viewer：「附件預覽」（預設）與「原始信件」兩個分頁。
// 附件來源是需登入的下載 API；信件一律以純文字顯示（後端已把 HTML 轉成文字），不載入外部圖片或腳本。
import { Button, Divider, Empty, Space, Tabs, Tag, Typography } from 'antd';
import { attachmentUrl, type ResumeAttachment, type ResumeEmail } from '../../api/resumes';
import { formatDateTime } from '../../lib/format';

function isPdf(attachment: ResumeAttachment): boolean {
  return attachment.file_name.toLowerCase().endsWith('.pdf');
}

function AttachmentPreview({ resumeId, attachments }: { resumeId: number; attachments: ResumeAttachment[] }) {
  if (attachments.length === 0) {
    // 大多數樣本沒有附件，這是常態
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="此履歷沒有附件，請查看原始信件" />;
  }
  const pdf = attachments.find(isPdf);
  return (
    <div>
      <Space wrap style={{ marginBottom: 12 }}>
        {attachments.map((attachment) => (
          <Space key={attachment.id} size={4}>
            <Typography.Text>{attachment.file_name}</Typography.Text>
            <Button size="small" href={attachmentUrl(resumeId, attachment.id, true)}>
              下載
            </Button>
          </Space>
        ))}
      </Space>
      {pdf !== undefined ? (
        <iframe
          title={`附件預覽：${pdf.file_name}`}
          src={attachmentUrl(resumeId, pdf.id)}
          style={{ width: '100%', height: 640, border: '1px solid rgba(128,128,128,0.3)', borderRadius: 8 }}
        />
      ) : null}
    </div>
  );
}

function EmailBlock({ email }: { email: ResumeEmail }) {
  return (
    <div>
      <Space direction="vertical" size={2} style={{ marginBottom: 8 }}>
        <span>
          <Typography.Text type="secondary">主旨：</Typography.Text>
          {email.subject ?? '（無主旨）'}
          {email.kind === '追問' && !email.is_read ? (
            <Tag color="red" style={{ marginLeft: 8 }}>
              新
            </Tag>
          ) : null}
        </span>
        <span>
          <Typography.Text type="secondary">寄件人：</Typography.Text>
          {email.sender}
        </span>
        <span>
          <Typography.Text type="secondary">收信時間：</Typography.Text>
          {formatDateTime(email.received_at)}
        </span>
      </Space>
      <div style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{email.body}</div>
    </div>
  );
}

function OriginalEmail({ emails }: { emails: ResumeEmail[] }) {
  const [original, ...followUps] = emails;
  if (original === undefined) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="沒有原始信件" />;
  }
  return (
    <div>
      <EmailBlock email={original} />
      <Divider orientation="left" plain>
        信件紀錄
      </Divider>
      {followUps.length === 0 ? (
        <Typography.Text type="secondary">沒有後續來信</Typography.Text>
      ) : (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          {followUps.map((email) => (
            <EmailBlock key={email.id} email={email} />
          ))}
        </Space>
      )}
    </div>
  );
}

export interface SourceViewerProps {
  resumeId: number;
  attachments: ResumeAttachment[];
  emails: ResumeEmail[];
  /** 切到「原始信件」分頁且有未讀追問信時呼叫，讓後端標為已讀 */
  onOpenEmails: () => void;
}

export function SourceViewer({ resumeId, attachments, emails, onOpenEmails }: SourceViewerProps) {
  const hasUnread = emails.some((email) => !email.is_read);
  return (
    <Tabs
      defaultActiveKey="attachments"
      onChange={(key) => {
        if (key === 'emails' && hasUnread) {
          onOpenEmails();
        }
      }}
      items={[
        {
          key: 'attachments',
          label: '附件預覽',
          children: <AttachmentPreview resumeId={resumeId} attachments={attachments} />,
        },
        {
          key: 'emails',
          label: hasUnread ? (
            <Space size={4}>
              原始信件
              <Tag color="red">新</Tag>
            </Space>
          ) : (
            '原始信件'
          ),
          children: <OriginalEmail emails={emails} />,
        },
      ]}
    />
  );
}
