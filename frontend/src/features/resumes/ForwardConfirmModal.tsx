// 轉寄確認彈窗（US-10，第二步：核對收件人與附件，確認寄出）
// 只負責畫面；寄出動作與結果由上層處理。
import { Button, Descriptions, Modal } from 'antd';
import type { ForwardDraft, ManagerOption } from './ForwardModal';

export interface ForwardConfirmModalProps {
  open: boolean;
  draft: ForwardDraft;
  managers: ManagerOption[];
  attachmentName: string | null;
  submitting: boolean;
  onBack: () => void; // 返回修改，保留輸入
  onConfirm: () => void;
  onCancel: () => void;
}

export function ForwardConfirmModal(props: ForwardConfirmModalProps) {
  const { open, draft, managers, attachmentName, submitting, onBack, onConfirm, onCancel } = props;
  const recipients = managers
    .filter((m) => draft.recipientIds.includes(m.id))
    .map((m) => `${m.name}（${m.department}）`)
    .join('、');
  const attachment = draft.includeAttachment && attachmentName ? attachmentName : '不附加';

  return (
    <Modal
      open={open}
      title="確認轉寄"
      onCancel={onCancel}
      closable={!submitting}
      maskClosable={false}
      footer={
        <>
          <Button onClick={onBack} disabled={submitting}>
            返回修改
          </Button>
          <Button onClick={onCancel} disabled={submitting}>
            取消
          </Button>
          <Button type="primary" onClick={onConfirm} loading={submitting}>
            確認寄出
          </Button>
        </>
      }
    >
      <Descriptions column={1} size="small">
        <Descriptions.Item label="收件人">{recipients || '—'}</Descriptions.Item>
        <Descriptions.Item label="主旨">{draft.subject}</Descriptions.Item>
        <Descriptions.Item label="附件">{attachment}</Descriptions.Item>
      </Descriptions>
    </Modal>
  );
}
