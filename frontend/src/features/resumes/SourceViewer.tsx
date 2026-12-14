// P04 來源：單封信件的內文（純文字，後端已把 HTML 轉成文字）與該信件的附件預覽。
// 由投遞紀錄的「檢視」抽屜使用；附件來源是需登入的 API。
import { Button, Space, Tag, Typography } from 'antd';
import { attachmentUrl, type ResumeAttachment, type ResumeEmail } from '../../api/resumes';
import { formatDateTime } from '../../lib/format';

function isPdf(attachment: ResumeAttachment): boolean {
  return attachment.file_name.toLowerCase().endsWith('.pdf');
}

/** 一封信：主旨、寄件人、時間與純文字內文 */
export function EmailBlock({ email }: { email: ResumeEmail }) {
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

/** 一封信的附件：列出檔名與下載，PDF 內嵌預覽（第一個 PDF） */
export function AttachmentList({ resumeId, attachments }: { resumeId: number; attachments: ResumeAttachment[] }) {
  if (attachments.length === 0) {
    return <Typography.Text type="secondary">這封信沒有附件</Typography.Text>;
  }
  const pdf = attachments.find(isPdf);
  return (
    <div>
      <Space direction="vertical" size={8} style={{ width: '100%' }}>
        {attachments.map((attachment) => (
          <Space key={attachment.id} size={8} wrap>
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
          style={{ width: '100%', height: 560, border: '1px solid rgba(128,128,128,0.3)', borderRadius: 8, marginTop: 12 }}
        />
      ) : null}
    </div>
  );
}
