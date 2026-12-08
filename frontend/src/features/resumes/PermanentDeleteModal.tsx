// P05 永久刪除確認彈窗（僅系統管理員可開啟）。確認後刪除資料列、信件、附件與備註，無法復原。
import { Alert, Modal, Typography } from 'antd';

export interface PermanentDeleteModalProps {
  open: boolean;
  /** 履歷姓名（或「未解析」），顯示在說明中，避免誤刪 */
  resumeName: string;
  submitting: boolean;
  errorMessage?: string;
  onConfirm: () => void;
  onCancel: () => void;
}

export function PermanentDeleteModal({
  open,
  resumeName,
  submitting,
  errorMessage,
  onConfirm,
  onCancel,
}: PermanentDeleteModalProps) {
  return (
    <Modal
      open={open}
      title="永久刪除這份履歷？"
      okText="永久刪除"
      cancelText="取消"
      okButtonProps={{ danger: true, loading: submitting }}
      cancelButtonProps={{ disabled: submitting }}
      maskClosable={false}
      onOk={onConfirm}
      onCancel={onCancel}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <Typography.Paragraph style={{ marginBottom: 0 }}>
          將永久刪除「{resumeName}」的履歷資料、所有信件、附件檔案與備註。<strong>此操作無法復原。</strong>
          刪除動作會保留在存取紀錄中。
        </Typography.Paragraph>
        {errorMessage !== undefined && errorMessage !== '' ? (
          <Alert type="error" showIcon message={errorMessage} />
        ) : null}
      </div>
    </Modal>
  );
}
