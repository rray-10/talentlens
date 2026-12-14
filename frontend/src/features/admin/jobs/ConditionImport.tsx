// P07 Excel 匯入：選完 Excel 直接跳出預覽彈窗，列出每一列的結果與錯誤；全部通過才能按「匯入」（有錯誤列整批不匯入）。
// 同一個上傳，後端依標題列判斷是哪一種表（回應的 kind）：
// - 職缺表（主管提供的徵才資料）：職缺、類型、用人量、部門、招募負責人、用人主管、必要條件、加分條件、開缺日、狀態；
//   新增職缺與其條件；系統已有的職缺只更新有填的條件欄，空白不動（backend/features/jobs/job_import.py）
// - 條件表：職缺、類型（必要／加分）、條件種類、條件內容；樣本見 docs/specs/職缺條件範本（虛構範例）.xlsx
import { useState } from 'react';
import { Alert, Button, Modal, Space, Spin, Table, Typography, message } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useQueryClient } from '@tanstack/react-query';
import { apiRequest, ApiError } from '../../../api/client';

interface ConditionRow {
  row: number;
  job_title: string;
  type: string;
  kind: string;
  raw: string;
  error: string | null;
}

interface JobRow {
  row: number;
  title: string;
  employment_type: string;
  headcount: string;
  department: string;
  recruiter: string;
  hiring_manager: string;
  required: string;
  preferred: string;
  opened_at: string;
  status: string;
  error: string | null;
  /** 不是錯誤的結果說明，例如「已有職缺，更新條件」 */
  result: string | null;
}

type PreviewResponse =
  | { kind: 'conditions'; rows: ConditionRow[]; summary: { valid: number; errors: number } }
  | { kind: 'jobs'; rows: JobRow[]; summary: { valid: number; updated: number; errors: number; skipped: number } };

/** 可寫入的列數：條件表為可匯入的條件；職缺表為新增加上更新條件的職缺 */
function writable(preview: PreviewResponse): number {
  return preview.kind === 'jobs' ? preview.summary.valid + preview.summary.updated : preview.summary.valid;
}

function resultText(error: string | null, note: string | null = null) {
  if (error !== null) return <Typography.Text type="danger">{error}</Typography.Text>;
  if (note !== null) return <Typography.Text type="secondary">{note}</Typography.Text>;
  return <Typography.Text type="success">可匯入</Typography.Text>;
}

// 條件格子內每行一條，預覽時保留換行
const multiline = (v: string) => <span style={{ whiteSpace: 'pre-line' }}>{v}</span>;

const CONDITION_COLUMNS: ColumnsType<ConditionRow> = [
  { title: '列', dataIndex: 'row', width: 60 },
  { title: '職缺', dataIndex: 'job_title' },
  { title: '類型', dataIndex: 'type', width: 80 },
  { title: '條件種類', dataIndex: 'kind', width: 110 },
  { title: '條件內容', dataIndex: 'raw' },
  { title: '結果', dataIndex: 'error', render: (v: string | null) => resultText(v) },
];

const JOB_COLUMNS: ColumnsType<JobRow> = [
  { title: '列', dataIndex: 'row', width: 50 },
  { title: '職缺', dataIndex: 'title' },
  { title: '類型', dataIndex: 'employment_type', width: 60 },
  { title: '用人量', dataIndex: 'headcount', width: 70 },
  { title: '部門', dataIndex: 'department', width: 80 },
  { title: '招募負責人', dataIndex: 'recruiter', width: 110 },
  { title: '用人主管', dataIndex: 'hiring_manager', width: 130 },
  { title: '必要條件', dataIndex: 'required', render: multiline },
  { title: '加分條件', dataIndex: 'preferred', render: multiline },
  { title: '開缺日', dataIndex: 'opened_at', width: 100 },
  { title: '狀態', dataIndex: 'status', width: 60 },
  { title: '結果', key: 'result', render: (_, r) => resultText(r.error, r.result) },
];

function summaryText(preview: PreviewResponse): string {
  const { valid, errors } = preview.summary;
  if (errors > 0) return `${errors} 列有錯誤，整批不會匯入（可匯入 ${valid} 列）`;
  if (preview.kind === 'jobs') {
    const { updated, skipped } = preview.summary;
    const parts = [
      valid > 0 ? `新增 ${valid} 個職缺` : null,
      updated > 0 ? `更新 ${updated} 個已有職缺的條件` : null,
      skipped > 0 ? `${skipped} 個已有職缺條件空白，略過` : null,
    ].filter((p): p is string => p !== null);
    return writable(preview) > 0 ? `可匯入：${parts.join('；')}` : `沒有要新增或更新的職缺；${parts.join('；')}`;
  }
  return `全部 ${valid} 列可以匯入`;
}

function uploadForm(file: File): FormData {
  const form = new FormData();
  form.append('file', file);
  return form;
}

export function ConditionImport() {
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [inputKey, setInputKey] = useState(0); // 換 key 清空檔案欄位，同一個檔案才能再選一次
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [importing, setImporting] = useState(false);
  const [error, setError] = useState<string | null>(null); // 讀檔失敗，顯示在卡片上
  const [importError, setImportError] = useState<string | null>(null); // 匯入失敗，顯示在彈窗內

  const close = () => {
    setFile(null);
    setPreview(null);
    setImportError(null);
    setInputKey((k) => k + 1);
  };

  // 選完檔案直接預覽，成功就打開預覽彈窗
  const runPreview = async (selected: File) => {
    setFile(selected);
    setPreview(null);
    setError(null);
    setImportError(null);
    setPreviewing(true);
    try {
      const result = await apiRequest<PreviewResponse>('/admin/job-conditions/import?dry_run=true', {
        method: 'POST',
        formData: uploadForm(selected),
      });
      setPreview(result);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : '預覽失敗，請確認檔案格式');
      setFile(null);
      setInputKey((k) => k + 1);
    } finally {
      setPreviewing(false);
    }
  };

  const runImport = async () => {
    if (file === null || preview === null) return;
    setImporting(true);
    setImportError(null);
    try {
      await apiRequest('/admin/job-conditions/import?dry_run=false', { method: 'POST', formData: uploadForm(file) });
      void message.success(
        preview.kind === 'jobs'
          ? `已新增 ${preview.summary.valid} 個職缺、更新 ${preview.summary.updated} 個職缺的條件`
          : '職缺條件已匯入，待確認的履歷已重新判定',
      );
      close();
      // 職缺列表（含條件數）、條件明細與履歷的判定結果都要重抓
      void queryClient.invalidateQueries({ queryKey: ['admin', 'jobs'] });
      void queryClient.invalidateQueries({ queryKey: ['resumes'] });
    } catch (e) {
      setImportError(e instanceof ApiError ? e.message : '匯入失敗');
    } finally {
      setImporting(false);
    }
  };

  const canImport = preview !== null && preview.summary.errors === 0 && writable(preview) > 0;

  return (
    <div style={{ border: '1px solid #e3e6eb', borderRadius: 8, padding: 16, marginBottom: 16, background: '#fff' }}>
      <Typography.Title level={5} style={{ marginTop: 0 }}>
        匯入職缺／職缺條件（Excel）
      </Typography.Title>
      <Typography.Text type="secondary">
        職缺表：每列一個職缺，欄位同下方列表，必要／加分條件每行一條「種類：內容」；系統已有的職缺只更新有填的條件欄，空白不動。
        條件表：每列一條條件，匯入後會重新判定所有未結案的履歷。有任何錯誤列時整批不會匯入。
      </Typography.Text>
      <Space wrap style={{ marginTop: 12 }}>
        <input
          key={inputKey}
          type="file"
          accept=".xlsx"
          aria-label="選擇職缺或職缺條件 Excel 檔"
          disabled={previewing}
          onChange={(e) => {
            const selected = e.target.files?.[0];
            if (selected !== undefined) void runPreview(selected);
          }}
        />
        {previewing ? (
          <Space size={6}>
            <Spin size="small" />
            <Typography.Text type="secondary">讀取中…</Typography.Text>
          </Space>
        ) : null}
      </Space>

      {error !== null ? <Alert type="error" showIcon message={error} style={{ marginTop: 12 }} /> : null}

      <Modal
        title={`匯入預覽：${file?.name ?? ''}`}
        open={preview !== null}
        onCancel={close}
        width={1200}
        maskClosable={false}
        destroyOnHidden
        footer={[
          <Button key="cancel" onClick={close} disabled={importing}>
            取消
          </Button>,
          <Button key="import" type="primary" onClick={() => void runImport()} disabled={!canImport} loading={importing}>
            匯入
          </Button>,
        ]}
      >
        {preview !== null ? (
          <>
            <Alert
              type={preview.summary.errors > 0 ? 'warning' : writable(preview) > 0 ? 'success' : 'info'}
              showIcon
              message={summaryText(preview)}
            />
            {importError !== null ? <Alert type="error" showIcon message={importError} style={{ marginTop: 8 }} /> : null}
            {preview.kind === 'jobs' ? (
              <Table<JobRow>
                size="small"
                style={{ marginTop: 8 }}
                rowKey="row"
                pagination={{ pageSize: 10, hideOnSinglePage: true }}
                dataSource={preview.rows}
                columns={JOB_COLUMNS}
              />
            ) : (
              <Table<ConditionRow>
                size="small"
                style={{ marginTop: 8 }}
                rowKey="row"
                pagination={{ pageSize: 10, hideOnSinglePage: true }}
                dataSource={preview.rows}
                columns={CONDITION_COLUMNS}
              />
            )}
          </>
        ) : null}
      </Modal>
    </div>
  );
}
