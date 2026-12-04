// 必選原因的彈窗（例如封存原因）。未選原因時確認鈕停用。
// 送出失敗時由呼叫端保持 open=true 並傳入 errorMessage，彈窗會留在畫面上。
import { useEffect, useState } from 'react';
import { Alert, Modal, Select } from 'antd';

export interface ReasonOption {
  value: string;
  label: string;
}

export interface ReasonModalProps {
  open: boolean;
  title: string;
  options: readonly ReasonOption[];
  onSubmit: (reason: string) => void;
  onCancel: () => void;
  errorMessage?: string;
}

export function ReasonModal({
  open,
  title,
  options,
  onSubmit,
  onCancel,
  errorMessage,
}: ReasonModalProps) {
  const [reason, setReason] = useState<string | undefined>(undefined);

  // 關閉後清除已選原因，下次開啟從空白開始
  useEffect(() => {
    if (!open) {
      setReason(undefined);
    }
  }, [open]);

  const handleOk = () => {
    if (reason !== undefined) {
      onSubmit(reason);
    }
  };

  return (
    <Modal
      open={open}
      title={title}
      okText="確認"
      cancelText="取消"
      okButtonProps={{ disabled: reason === undefined }}
      maskClosable={false}
      keyboard
      onOk={handleOk}
      onCancel={onCancel}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <Select
          placeholder="請選擇原因"
          style={{ width: '100%' }}
          value={reason}
          options={options.map((option) => ({ value: option.value, label: option.label }))}
          onChange={setReason}
        />
        {errorMessage !== undefined && errorMessage !== '' ? (
          <Alert type="error" message={errorMessage} showIcon />
        ) : null}
      </div>
    </Modal>
  );
}
