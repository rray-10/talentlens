// P03「匯入信件」彈窗（US-17）：選檔（只收 .eml，一次最多 50 封、單檔 10 MB）→ 匯入 → 結果摘要。
// 不合格的檔案標紅並排除；至少一個合格檔案才能按「開始匯入」。匯入中不可關閉。
import { useState } from 'react';
import { Alert, Button, Modal, Space, Typography, Upload, message } from 'antd';
import { InboxOutlined } from '@ant-design/icons';
import { ApiError } from '../../api/client';
import { importEmlFiles, type ImportResult } from '../../api/imports';

const MAX_FILES = 50;
const MAX_FILE_BYTES = 10 * 1024 * 1024; // 10 MB

interface CandidateFile {
  uid: string;
  file: File;
  /** 不合格的原因；undefined 表示合格 */
  problem?: string;
}

function checkFile(file: File, accepted: number): string | undefined {
  if (!file.name.toLowerCase().endsWith('.eml')) {
    return '副檔名不是 .eml';
  }
  if (file.size > MAX_FILE_BYTES) {
    return '單檔超過 10 MB';
  }
  if (accepted >= MAX_FILES) {
    return `一次最多 ${MAX_FILES} 封，超出部分未加入`;
  }
  return undefined;
}

type Tone = 'success' | 'warning' | 'danger' | 'secondary';

/** 結果頁依分類分組顯示；標題與說明用人話，避免只看到代碼。 */
const RESULT_GROUPS: { outcome: string; title: string; hint: string; tone?: Tone }[] = [
  { outcome: '新增', title: '已新增履歷', hint: '已建立新的履歷。同一人投遞同一職缺會標為重複投遞，仍會建立履歷。', tone: 'success' },
  { outcome: '追問掛回', title: '追問已掛回原履歷', hint: '這些是應徵者的補充信，已加到他的履歷底下。' },
  { outcome: '已存在略過', title: '先前已匯入，本次未重複寫入', hint: '同一封信已經匯入過，沒有新增資料。', tone: 'secondary' },
  { outcome: '略過', title: '略過，未建立履歷', hint: '非應徵信或尚未支援的格式。找不到原應徵信的追問會保留，原信匯入後自動掛回。', tone: 'warning' },
  { outcome: '無法讀取', title: '無法讀取，需人工處理', hint: '檔案格式或內容有問題，請確認檔案後重新匯入。', tone: 'danger' },
];

/** 關閉彈窗後的提示。只有真的新增履歷或掛回追問才算成功；全部略過時要明確說明。 */
function completionToast(result: ImportResult): { type: 'success' | 'warning'; text: string } {
  const created = result.added;
  const followed = result.followup;
  if (created + followed === 0) {
    return {
      type: 'warning',
      text: `沒有新增任何履歷（已匯入過 ${result.duplicate}、略過 ${result.skipped}、無法讀取 ${result.unreadable}）`,
    };
  }
  const parts = [`新增 ${created} 筆履歷`];
  if (followed > 0) {
    parts.push(`掛回 ${followed} 封追問`);
  }
  if (result.unreadable > 0) {
    parts.push(`${result.unreadable} 封無法讀取`);
  }
  return { type: 'success', text: parts.join('，') };
}

export interface ImportEmailsModalProps {
  open: boolean;
  onClose: () => void;
  /** 按「完成」關閉後呼叫，P03 會重新查詢列表 */
  onDone: () => void;
}

export function ImportEmailsModal({ open, onClose, onDone }: ImportEmailsModalProps) {
  const [candidates, setCandidates] = useState<CandidateFile[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<ImportResult | undefined>(undefined);
  const [errorMessage, setErrorMessage] = useState<string | undefined>(undefined);

  const validCount = candidates.filter((c) => c.problem === undefined).length;

  const reset = () => {
    setCandidates([]);
    setResult(undefined);
    setErrorMessage(undefined);
  };

  const handleClose = () => {
    if (submitting) {
      return;
    }
    reset();
    onClose();
  };

  // Upload 的 beforeUpload 會逐檔呼叫；這裡累加到清單，不真的上傳（回傳 false）
  const addFiles = (files: File[]) => {
    setCandidates((previous) => {
      const next = [...previous];
      let accepted = next.filter((c) => c.problem === undefined).length;
      for (const file of files) {
        const problem = checkFile(file, accepted);
        if (problem === undefined) {
          accepted += 1;
        }
        next.push({ uid: `${file.name}-${file.size}-${file.lastModified}-${next.length}`, file, problem });
      }
      return next;
    });
  };

  const removeFile = (uid: string) => {
    setCandidates((previous) => previous.filter((c) => c.uid !== uid));
  };

  const start = async () => {
    const files = candidates.filter((c) => c.problem === undefined).map((c) => c.file);
    if (files.length === 0) {
      return;
    }
    setSubmitting(true);
    setErrorMessage(undefined);
    try {
      const summary = await importEmlFiles(files);
      setResult(summary);
    } catch (error) {
      setErrorMessage(error instanceof ApiError ? error.message : '匯入失敗，請稍後再試');
    } finally {
      setSubmitting(false);
    }
  };

  const finish = () => {
    const finished = result;
    reset();
    onClose();
    if (finished !== undefined) {
      const toast = completionToast(finished);
      if (toast.type === 'success') {
        message.success(toast.text);
      } else {
        message.warning(toast.text);
      }
      onDone();
    }
  };

  const footer = result !== undefined
    ? [<Button key="done" type="primary" onClick={finish}>完成</Button>]
    : [
        <Button key="cancel" onClick={handleClose} disabled={submitting}>取消</Button>,
        <Button
          key="start"
          type="primary"
          loading={submitting}
          disabled={validCount === 0}
          onClick={() => void start()}
        >
          開始匯入{validCount > 0 ? `（${validCount} 封）` : ''}
        </Button>,
      ];

  return (
    <Modal
      open={open}
      title="匯入信件（.eml）"
      width={640}
      onCancel={handleClose}
      closable={!submitting}
      maskClosable={!submitting}
      footer={footer}
      destroyOnClose
    >
      {result === undefined ? (
        <Space direction="vertical" size="middle" style={{ width: '100%' }}>
          <Typography.Text type="secondary">
            只接受 .eml，一次最多 {MAX_FILES} 封、單檔 10 MB。
          </Typography.Text>
          <Upload.Dragger
            multiple
            accept=".eml"
            showUploadList={false}
            disabled={submitting}
            beforeUpload={(file, fileList) => {
              // 同一批會逐檔觸發；只在最後一檔時加入整批，避免重複
              if (fileList[fileList.length - 1] === file) {
                addFiles(fileList);
              }
              return false;
            }}
          >
            <p className="ant-upload-drag-icon">
              <InboxOutlined aria-hidden="true" />
            </p>
            <p className="ant-upload-text">點擊或拖曳 .eml 檔案到這裡</p>
          </Upload.Dragger>
          {candidates.length > 0 && (
            <ul style={{ listStyle: 'none', padding: 0, margin: 0, maxHeight: 240, overflowY: 'auto' }}>
              {candidates.map((c) => (
                <li key={c.uid} style={{ display: 'flex', justifyContent: 'space-between', gap: 12, padding: '4px 0' }}>
                  <Typography.Text type={c.problem ? 'danger' : undefined} ellipsis>
                    {c.file.name}
                    {c.problem ? `（${c.problem}，不會匯入）` : ''}
                  </Typography.Text>
                  <Button type="link" size="small" onClick={() => removeFile(c.uid)} disabled={submitting}>
                    移除
                  </Button>
                </li>
              ))}
            </ul>
          )}
          {errorMessage !== undefined && <Alert type="error" showIcon message={errorMessage} />}
        </Space>
      ) : (
        <ImportResultView result={result} />
      )}
    </Modal>
  );
}

export interface ImportResultViewProps {
  result: ImportResult;
  /** 不列出明細的分類（例如同步信件時「已存在略過」通常很多，只顯示數量） */
  hiddenOutcomes?: readonly string[];
}

/** 匯入結果摘要：總數與依分類分組的明細。匯入信件與同步信件共用 */
export function ImportResultView({ result, hiddenOutcomes = [] }: ImportResultViewProps) {
  return (
    <Space direction="vertical" size="middle" style={{ width: '100%' }}>
      <Alert
        type={result.added > 0 ? 'success' : 'warning'}
        showIcon
        message={result.added > 0 ? `新增 ${result.added} 筆履歷` : '沒有新增任何履歷'}
        description={`共 ${result.total} 封：已匯入過 ${result.duplicate}、追問掛回 ${result.followup}、略過 ${result.skipped}、無法讀取 ${result.unreadable}`}
      />
      {RESULT_GROUPS.filter((group) => !hiddenOutcomes.includes(group.outcome)).map((group) => {
        const items = result.results.filter((r) => r.outcome === group.outcome);
        if (items.length === 0) {
          return null;
        }
        return (
          <div key={group.outcome}>
            <Typography.Text strong type={group.tone}>
              {group.title}（{items.length}）
            </Typography.Text>
            <Typography.Text type="secondary" style={{ display: 'block', fontSize: 12 }}>
              {group.hint}
            </Typography.Text>
            <ul style={{ listStyle: 'none', padding: 0, margin: '6px 0 0', maxHeight: 200, overflowY: 'auto' }}>
              {items.map((r, index) => (
                <li key={`${r.file_name}-${index}`} style={{ padding: '4px 0' }}>
                  <Typography.Text ellipsis={{ tooltip: r.file_name }} style={{ display: 'block', maxWidth: '100%' }}>
                    {r.file_name}
                  </Typography.Text>
                  {r.detail !== '' && (
                    <Typography.Text type="secondary" style={{ display: 'block', paddingLeft: 12, fontSize: 12 }}>
                      {r.detail}
                    </Typography.Text>
                  )}
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </Space>
  );
}
