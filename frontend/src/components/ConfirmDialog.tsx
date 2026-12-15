// 確認視窗。取消、右上 ×、Esc 都只關閉、不送出；危險操作時確認鈕為紅色，焦點預設在取消
import type { ReactNode } from 'react';
import { Modal } from 'antd';

export interface ConfirmDialogProps {
  open: boolean;
  title: string;
  content?: ReactNode;
  danger?: boolean;
  confirmText: string;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  content,
  danger = false,
  confirmText,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  return (
    <Modal
      open={open}
      title={title}
      okText={confirmText}
      cancelText="取消"
      okButtonProps={{ danger }}
      // 危險操作時預設焦點在取消，避免誤按紅色確認鈕
      cancelButtonProps={{ autoFocus: danger }}
      maskClosable={false}
      keyboard
      onOk={onConfirm}
      onCancel={onCancel}
    >
      {content}
    </Modal>
  );
}
