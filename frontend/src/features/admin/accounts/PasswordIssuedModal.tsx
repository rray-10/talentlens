// 新密碼顯示彈窗：密碼只顯示這一次。取消、右上 ×、Esc 都只關閉。
import { Alert, Button, Modal, Typography } from 'antd';

export interface PasswordIssuedModalProps {
  open: boolean;
  title: string;
  email: string;
  password: string;
  onClose: () => void;
}

export function PasswordIssuedModal({ open, title, email, password, onClose }: PasswordIssuedModalProps) {
  return (
    <Modal
      open={open}
      title={title}
      onCancel={onClose}
      maskClosable={false}
      keyboard
      footer={
        <Button type="primary" onClick={onClose}>
          關閉
        </Button>
      }
    >
      <Alert
        type="warning"
        showIcon
        message="此密碼只顯示這一次"
        description="關閉後無法再查看。請立即交給帳號擁有人，並提醒對方登入後妥善保管。"
        style={{ marginBottom: 16 }}
      />
      <div style={{ marginBottom: 8 }}>
        <Typography.Text type="secondary">帳號</Typography.Text>
        <div>
          <Typography.Text code>{email}</Typography.Text>
        </div>
      </div>
      <div>
        <Typography.Text type="secondary">新密碼</Typography.Text>
        <div>
          <Typography.Text code copyable={{ text: password, tooltips: ['複製密碼', '已複製'] }} style={{ fontSize: 18 }}>
            {password}
          </Typography.Text>
        </div>
      </div>
    </Modal>
  );
}
