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
    const wasResult = result !== undefined;
    reset();
    onClose();
    if (wasResult) {
      message.success('匯入完成');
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
        <Space direction="vertical" size="middle" style={{ width: '100%' }}>
          <Typography.Text>
            共 {result.total} 封：新增 {result.added}、已存在略過 {result.duplicate}、追問掛回 {result.followup}、略過 {result.skipped}、無法讀取 {result.unreadable}
          </Typography.Text>
          {result.results.some((r) => r.outcome !== '新增') && (
            <ul style={{ listStyle: 'none', padding: 0, margin: 0, maxHeight: 260, overflowY: 'auto' }}>
              {result.results
                .filter((r) => r.outcome !== '新增')
                .map((r, index) => (
                  <li key={`${r.file_name}-${index}`} style={{ padding: '3px 0' }}>
                    <Typography.Text type={r.outcome === '無法讀取' ? 'danger' : 'warning'}>
                      【{r.outcome}】{r.file_name}
                    </Typography.Text>
                    {r.detail !== '' && (
                      <Typography.Text type="secondary" style={{ display: 'block', paddingLeft: 12 }}>
                        {r.detail}
                      </Typography.Text>
                    )}
                  </li>
                ))}
            </ul>
          )}
        </Space>
      )}
    </Modal>
  );
}
