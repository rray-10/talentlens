// P03／P04 的按鈕預留位置：由其他組員接上自己的彈窗。
//
// 接法：只改本檔中「自己那個元件」的內容（開啟自己的彈窗），props 不變；P03、P04 頁面不用改。
// 完成後呼叫 props 的 onDone，頁面會重新查詢。權限（哪些角色看得到按鈕）由頁面處理，這裡不用判斷。
//
//   ImportEmailsButton  P03 Page Header「匯入信件」   → Aiden（US-17，彈窗在 features/importer/）
//   BatchArchiveButton  P03 批次操作列「批次封存」    → 欣芮（US-12，封存原因彈窗）
//   ForwardButton       P04 動作列「轉寄」           → 阿圭（US-10，轉寄與轉寄確認彈窗）
//   ArchiveButton       P04 動作列「封存」           → 欣芮（US-12）
//   RestoreButton       P04 已封存時的「還原」        → 欣芮（US-13）
//   ExportExcelButton   P03 Page Header「匯出 Excel」 → wei
//   SyncEmailsButton    P03 Page Header「同步信件」   → wei
import { useState } from 'react';
import { Button, Modal, Tooltip, Typography, message } from 'antd';
import { ApiError } from '../../api/client';
import {
  archiveResume,
  batchArchiveResumes,
  downloadResumeExcel,
  restoreResume,
  type ResumeListParams,
} from '../../api/resumes';
import { ReasonModal } from '../../components/ReasonModal';
import { syncMailbox, type SyncResult } from '../../api/imports';
import { ImportEmailsModal, ImportResultView } from '../importer/ImportEmailsModal';
import { ARCHIVE_REASONS, type ArchiveReason } from '../../lib/constants';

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

const ARCHIVE_REASON_OPTIONS = ARCHIVE_REASONS.map((reason) => ({ value: reason, label: reason }));

function isArchiveReason(value: string): value is ArchiveReason {
  return (ARCHIVE_REASONS as readonly string[]).includes(value);
}

/** 後端回傳的 ApiError 直接顯示其訊息；其他錯誤（網路等）用後備文字 */
function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

/**
 * 交給 wei 的功能預留按鈕（匯出所選）。
 * 灰色、hover 顯示「wei 開發中」，點擊只跳出同樣的提示；不是 disabled，所以提示才能觸發。
 * 接上功能時：替換這個元件的 onClick 與樣式即可，頁面不用改。
 */
export function WeiPendingButton({ label }: { label: string }) {
  return (
    <Tooltip title="wei 開發中">
      <Button
        aria-disabled="true"
        onClick={() => message.info('wei 開發中')}
        style={{ background: '#f0f0f0', borderColor: '#d9d9d9', color: '#8c8c8c', cursor: 'not-allowed' }}
      >
        {label}
      </Button>
    </Tooltip>
  );
}

export interface ExportExcelButtonProps {
  /** 列表目前的查詢條件（與網址同步）；page 會被忽略，匯出全部符合的筆數 */
  params: ResumeListParams;
  /** 目前沒有任何符合的履歷時停用 */
  disabled?: boolean;
}

function exportFileName(now: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}`;
  return `履歷_${stamp}.xlsx`;
}

/** 依目前篩選、搜尋與排序下載 Excel；後端控管權限、資料範圍與筆數上限 */
export function ExportExcelButton({ params, disabled = false }: ExportExcelButtonProps) {
  const [loading, setLoading] = useState(false);

  const download = async () => {
    setLoading(true);
    try {
      const blob = await downloadResumeExcel(params);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = exportFileName(new Date());
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      message.error(errorText(error, '匯出失敗，請稍後再試'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Button loading={loading} disabled={disabled} onClick={() => void download()}>
      匯出 Excel
    </Button>
  );
}

export interface SyncEmailsButtonProps {
  /** 同步完成且有新資料時呼叫，P03 會重新查詢列表 */
  onDone: () => void;
}

/** 同步後的提示；沒有新信時只顯示提示，不開結果彈窗 */
function hasNews(result: SyncResult): boolean {
  return result.added + result.followup + result.unreadable > 0 || result.has_more;
}

/** 從收信信箱抓新信（與每日 09:00 排程同一個流程）；有新資料時顯示結果摘要 */
export function SyncEmailsButton({ onDone }: SyncEmailsButtonProps) {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<SyncResult | undefined>(undefined);

  const sync = async () => {
    setLoading(true);
    try {
      const summary = await syncMailbox();
      if (hasNews(summary)) {
        setResult(summary);
      } else {
        message.info('沒有新的履歷信件');
      }
    } catch (error) {
      message.error(errorText(error, '同步失敗，請稍後再試'));
    } finally {
      setLoading(false);
    }
  };

  const finish = () => {
    setResult(undefined);
    onDone();
  };

  return (
    <>
      <Button loading={loading} onClick={() => void sync()}>
        同步信件
      </Button>
      <Modal
        open={result !== undefined}
        title="同步信件結果"
        width={640}
        onCancel={finish}
        footer={[
          <Button key="done" type="primary" onClick={finish}>
            完成
          </Button>,
        ]}
        destroyOnClose
      >
        {result !== undefined && (
          <>
            {result.has_more && (
              <Typography.Paragraph type="warning">
                信件較多，本次只處理了一部分；請再按一次「同步信件」繼續。
              </Typography.Paragraph>
            )}
            <ImportResultView result={result} hiddenOutcomes={['已存在略過']} />
          </>
        )}
      </Modal>
    </>
  );
}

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

export interface BatchArchiveButtonProps {
  /** 已勾選的履歷 id（同一頁內） */
  resumeIds: number[];
  /** 封存成功後呼叫，P03 會清除勾選並重新查詢；archivedCount 供頁面顯示「已封存 N 筆」 */
  onDone: (archivedCount: number) => void;
}

export function BatchArchiveButton({ resumeIds, onDone }: BatchArchiveButtonProps) {
  const [open, setOpen] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | undefined>(undefined);

  const close = () => {
    setOpen(false);
    setErrorMessage(undefined);
  };

  const submit = async (reason: string) => {
    if (!isArchiveReason(reason)) {
      return;
    }
    setErrorMessage(undefined);
    try {
      const result = await batchArchiveResumes(resumeIds, reason);
      const archivedCount = result.succeeded.length;
      if (archivedCount === 0 && result.failed.length > 0) {
        // 全部失敗：留在彈窗，讓使用者知道原因
        setErrorMessage(`沒有任何履歷封存成功：${result.failed[0].message}`);
        return;
      }
      close();
      if (result.failed.length > 0) {
        message.warning(`已封存 ${archivedCount} 筆，${result.failed.length} 筆未封存`);
      } else {
        message.success(`已封存 ${archivedCount} 筆`);
      }
      onDone(archivedCount);
    } catch (error) {
      setErrorMessage(errorText(error, '批次封存失敗，請稍後再試'));
    }
  };

  return (
    <>
      <Button onClick={() => setOpen(true)}>批次封存</Button>
      <ReasonModal
        open={open}
        title={`封存 ${resumeIds.length} 筆履歷`}
        options={ARCHIVE_REASON_OPTIONS}
        onSubmit={(reason) => void submit(reason)}
        onCancel={close}
        errorMessage={errorMessage}
      />
    </>
  );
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

export function ArchiveButton({ resumeId, onDone }: ArchiveButtonProps) {
  const [open, setOpen] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | undefined>(undefined);

  const close = () => {
    setOpen(false);
    setErrorMessage(undefined);
  };

  const submit = async (reason: string) => {
    if (!isArchiveReason(reason)) {
      return;
    }
    setErrorMessage(undefined);
    try {
      await archiveResume(resumeId, reason);
      close();
      message.success('已封存');
      onDone();
    } catch (error) {
      setErrorMessage(errorText(error, '封存失敗，請稍後再試'));
    }
  };

  return (
    <>
      <Button onClick={() => setOpen(true)}>封存</Button>
      <ReasonModal
        open={open}
        title="封存履歷"
        options={ARCHIVE_REASON_OPTIONS}
        onSubmit={(reason) => void submit(reason)}
        onCancel={close}
        errorMessage={errorMessage}
      />
    </>
  );
}

export interface RestoreButtonProps {
  resumeId: number;
  /** 還原成功後呼叫，P04 會重新載入 */
  onDone: () => void;
}

export function RestoreButton({ resumeId, onDone }: RestoreButtonProps) {
  const confirmRestore = () => {
    Modal.confirm({
      title: '還原這份履歷？',
      content: '還原後會回到履歷列表，狀態維持封存前的狀態。',
      okText: '還原',
      cancelText: '取消',
      onOk: async () => {
        try {
          await restoreResume(resumeId);
          message.success('已還原');
          onDone();
        } catch (error) {
          message.error(errorText(error, '還原失敗，請稍後再試'));
        }
      },
    });
  };

  return <Button onClick={confirmRestore}>還原</Button>;
}
