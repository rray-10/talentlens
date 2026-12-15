// P03／P04 的按鈕預留位置：由其他組員接上自己的彈窗。
//
// 接法：只改本檔中「自己那個元件」的內容（開啟自己的彈窗），props 不變；P03、P04 頁面不用改。
// 完成後呼叫 props 的 onDone，頁面會重新查詢。權限（哪些角色看得到按鈕）由頁面處理，這裡不用判斷。
//
//   ImportEmailsButton  P03 Page Header「匯入信件」   → Aiden（US-17，彈窗在 features/importer/）
//   ExportExcelButton   P03 Page Header「匯出 Excel」 → wei
//   SyncEmailsButton    P03 Page Header「同步信件」   → wei
import { useState } from 'react';
import { Button, Modal, Tooltip, Typography, message } from 'antd';
import { ApiError } from '../../api/client';
import { downloadResumeExcel, type ResumeListParams } from '../../api/resumes';
import { syncMailbox, type SyncResult } from '../../api/imports';
import { ImportEmailsModal, ImportResultView } from '../importer/ImportEmailsModal';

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
