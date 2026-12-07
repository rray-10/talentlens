// 轉寄彈窗（US-10，第一步：選收件人、編輯主旨與內文）
// 只負責畫面與基本檢查，不呼叫 API；送出資料由上層處理。
import { useState } from 'react';
import { Checkbox, Input, Modal, Space, Typography } from 'antd';

export interface ManagerOption {
  id: number;
  name: string;
  department: string;
}

export interface ForwardDraft {
  recipientIds: number[];
  subject: string;
  body: string;
  includeAttachment: boolean;
}

export interface ForwardModalProps {
  open: boolean;
  applicantName: string;
  managers: ManagerOption[];
  attachmentName: string | null; // 沒有附件時傳 null
  initialDraft: ForwardDraft;
  onCancel: () => void;
  onNext: (draft: ForwardDraft) => void;
}

export function defaultSubject(jobTitle: string, applicantName: string): string {
  return `[履歷推薦] ${jobTitle}－${applicantName}`;
}

export function ForwardModal(props: ForwardModalProps) {
  const { open, applicantName, managers, attachmentName, initialDraft, onCancel, onNext } = props;
  const [draft, setDraft] = useState<ForwardDraft>(initialDraft);
  const [error, setError] = useState<string>('');

  const handleNext = () => {
    if (draft.recipientIds.length === 0) {
      setError('請至少選擇一位收件人。');
      return;
    }
    if (draft.subject.trim() === '') {
      setError('主旨不可空白。');
      return;
    }
    setError('');
    onNext(draft);
  };

  return (
    <Modal
      open={open}
      title={`轉寄履歷：${applicantName}`}
      okText="下一步"
      cancelText="取消"
      onOk={handleNext}
      onCancel={onCancel}
      destroyOnClose
    >
      <Space direction="vertical" size={16} style={{ width: '100%' }}>
        <div>
          <Typography.Text strong>收件人（用人主管，可多選）</Typography.Text>
          <Checkbox.Group
            style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 8 }}
            value={draft.recipientIds}
            onChange={(values) => {
              setError('');
              setDraft({ ...draft, recipientIds: values.map(Number) });
            }}
            options={managers.map((m) => ({
              label: `${m.name}（${m.department}）`,
              value: m.id,
            }))}
          />
        </div>

        <div>
          <Typography.Text strong>主旨</Typography.Text>
          <Input
            style={{ marginTop: 8 }}
            value={draft.subject}
            onChange={(e) => setDraft({ ...draft, subject: e.target.value })}
          />
        </div>

        <div>
          <Typography.Text strong>內文</Typography.Text>
          <Input.TextArea
            style={{ marginTop: 8 }}
            rows={5}
            value={draft.body}
            onChange={(e) => setDraft({ ...draft, body: e.target.value })}
          />
        </div>

        <Checkbox
          disabled={attachmentName === null}
          checked={draft.includeAttachment && attachmentName !== null}
          onChange={(e) => setDraft({ ...draft, includeAttachment: e.target.checked })}
        >
          {attachmentName ? `附加原始履歷：${attachmentName}` : '此履歷沒有可附加的附件'}
        </Checkbox>

        {error && <Typography.Text type="danger">{error}</Typography.Text>}
      </Space>
    </Modal>
  );
}
