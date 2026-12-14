// P07 職缺條件匯入：選擇 Excel、預覽每一列的結果與錯誤；全部通過才能匯入（有錯誤列整批不匯入）。
// 欄位：職缺、類型（必要／加分）、條件種類、條件內容；樣本見 docs/specs/職缺條件範本（虛構範例）.xlsx
import { useState } from 'react';
import { Alert, Button, Space, Table, Typography, message } from 'antd';
import { useQueryClient } from '@tanstack/react-query';
import { apiRequest, ApiError } from '../../../api/client';

interface PreviewRow {
  row: number;
  job_title: string;
  type: string;
  kind: string;
  raw: string;
  error: string | null;
}

interface PreviewResponse {
  rows: PreviewRow[];
  summary: { valid: number; errors: number; by_job: Record<string, { 必要: number; 加分: number }> };
}

function uploadForm(file: File): FormData {
  const form = new FormData();
  form.append('file', file);
  return form;
}

export function ConditionImport() {
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const reset = () => {
    setPreview(null);
    setError(null);
  };

  const runPreview = async () => {
    if (file === null) return;
    setBusy(true);
    setError(null);
    try {
      const result = await apiRequest<PreviewResponse>('/admin/job-conditions/import?dry_run=true', {
        method: 'POST',
        formData: uploadForm(file),
      });
      setPreview(result);
    } catch (e) {
      setPreview(null);
      setError(e instanceof ApiError ? e.message : '預覽失敗，請確認檔案格式');
    } finally {
      setBusy(false);
    }
  };

  const runImport = async () => {
    if (file === null || preview === null) return;
    setBusy(true);
    try {
      await apiRequest('/admin/job-conditions/import?dry_run=false', { method: 'POST', formData: uploadForm(file) });
      void message.success('職缺條件已匯入，待確認的履歷已重新判定');
      setFile(null);
      reset();
      void queryClient.invalidateQueries({ queryKey: ['resumes'] });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : '匯入失敗');
    } finally {
      setBusy(false);
    }
  };

  const canImport = preview !== null && preview.summary.errors === 0 && preview.summary.valid > 0;

  return (
    <div style={{ border: '1px solid #e3e6eb', borderRadius: 8, padding: 16, marginBottom: 16, background: '#fff' }}>
      <Typography.Title level={5} style={{ marginTop: 0 }}>
        匯入職缺條件（Excel）
      </Typography.Title>
      <Typography.Text type="secondary">
        每列一條條件；有任何錯誤列時整批不會匯入。匯入後會重新判定所有未結案的履歷。
      </Typography.Text>
      <Space wrap style={{ marginTop: 12 }}>
        <input
          type="file"
          accept=".xlsx"
          aria-label="選擇職缺條件 Excel 檔"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            reset();
          }}
        />
        <Button onClick={() => void runPreview()} disabled={file === null} loading={busy && preview === null}>
          預覽
        </Button>
        <Button type="primary" onClick={() => void runImport()} disabled={!canImport} loading={busy && preview !== null}>
          匯入
        </Button>
      </Space>

      {error !== null ? <Alert type="error" showIcon message={error} style={{ marginTop: 12 }} /> : null}

      {preview !== null ? (
        <div style={{ marginTop: 12 }}>
          <Alert
            type={preview.summary.errors === 0 ? 'success' : 'warning'}
            showIcon
            message={
              preview.summary.errors === 0
                ? `全部 ${preview.summary.valid} 列可以匯入`
                : `${preview.summary.errors} 列有錯誤，整批不會匯入（可匯入 ${preview.summary.valid} 列）`
            }
          />
          <Table<PreviewRow>
            size="small"
            style={{ marginTop: 8 }}
            rowKey="row"
            pagination={{ pageSize: 10, hideOnSinglePage: true }}
            dataSource={preview.rows}
            columns={[
              { title: '列', dataIndex: 'row', width: 60 },
              { title: '職缺', dataIndex: 'job_title' },
              { title: '類型', dataIndex: 'type', width: 80 },
              { title: '條件種類', dataIndex: 'kind', width: 110 },
              { title: '條件內容', dataIndex: 'raw' },
              {
                title: '結果',
                dataIndex: 'error',
                render: (v: string | null) => (v === null ? <Typography.Text type="success">可匯入</Typography.Text> : <Typography.Text type="danger">{v}</Typography.Text>),
              },
            ]}
          />
        </div>
      ) : null}
    </div>
  );
}
