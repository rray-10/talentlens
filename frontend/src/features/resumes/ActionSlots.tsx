// P03／P04 的按鈕預留位置：由其他組員接上自己的彈窗。
//
// 接法：只改本檔中「自己那個元件」的內容（開啟自己的彈窗），props 不變；P03、P04 頁面不用改。
// 完成後呼叫 props 的 onDone，頁面會重新查詢。權限（哪些角色看得到按鈕）由頁面處理，這裡不用判斷。
//
//   ImportEmailsButton  P03 Page Header「匯入信件」   → Aiden（US-17）
//   BatchArchiveButton  P03 批次操作列「批次封存」    → 欣芮（US-12，封存原因彈窗）
//   ForwardButton       P04 動作列「轉寄」           → 阿圭（US-10，轉寄與轉寄確認彈窗）
//   ArchiveButton       P04 動作列「封存」           → 欣芮（US-12）
//   RestoreButton       P04 已封存時的「還原」        → 欣芮（US-13）
import { Button, Tooltip } from 'antd';

function Placeholder({
  label,
  owner,
  primary = false,
}: {
  label: string;
  owner: string;
  primary?: boolean;
}) {
  return (
    <Tooltip title={`${owner}開發中`}>
      <Button type={primary ? 'primary' : 'default'} disabled>
        {label}
      </Button>
    </Tooltip>
  );
}

export interface ImportEmailsButtonProps {
  /** 匯入完成（按「完成」關閉彈窗）後呼叫，P03 會重新查詢列表 */
  onDone: () => void;
}

export function ImportEmailsButton(_props: ImportEmailsButtonProps) {
  return <Placeholder label="匯入信件" owner="Aiden" />;
}

export interface BatchArchiveButtonProps {
  /** 已勾選的履歷 id（同一頁內） */
  resumeIds: number[];
  /** 封存成功後呼叫，P03 會清除勾選並重新查詢；archivedCount 供頁面顯示「已封存 N 筆」 */
  onDone: (archivedCount: number) => void;
}

export function BatchArchiveButton(_props: BatchArchiveButtonProps) {
  return <Placeholder label="批次封存" owner="欣芮" />;
}

export interface ForwardButtonProps {
  resumeId: number;
  /** 轉寄成功後呼叫，P04 會重新載入摘要、狀態與轉寄紀錄 */
  onDone: () => void;
}

export function ForwardButton(_props: ForwardButtonProps) {
  return <Placeholder label="轉寄" owner="阿圭" primary />;
}

export interface ArchiveButtonProps {
  resumeId: number;
  /** 封存成功後呼叫，P04 會導回列表（帶原 query string） */
  onDone: () => void;
}

export function ArchiveButton(_props: ArchiveButtonProps) {
  return <Placeholder label="封存" owner="欣芮" />;
}

export interface RestoreButtonProps {
  resumeId: number;
  /** 還原成功後呼叫，P04 會重新載入 */
  onDone: () => void;
}

export function RestoreButton(_props: RestoreButtonProps) {
  return <Placeholder label="還原" owner="欣芮" />;
}
