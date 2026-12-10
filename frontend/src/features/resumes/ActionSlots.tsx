// P03 工具列的「匯入信件」按鈕。彈窗在 features/importer/（Aiden）。
// 轉寄、封存、還原、永久刪除已移除（第一階段，見 wireframe C-01、C-02、C-03）。
import { useState } from 'react';
import { Button } from 'antd';
import { ImportEmailsModal } from '../importer/ImportEmailsModal';

export interface ImportEmailsButtonProps {
  /** 匯入完成（按「完成」關閉彈窗）後呼叫，P03 會重新查詢列表 */
  onDone: () => void;
}

export function ImportEmailsButton({ onDone }: ImportEmailsButtonProps) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button onClick={() => setOpen(true)}>匯入信件</Button>
      <ImportEmailsModal open={open} onClose={() => setOpen(false)} onDone={onDone} />
    </>
  );
}
