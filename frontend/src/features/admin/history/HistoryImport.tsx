// 歷史紀錄 Excel 匯入：與職缺匯入相同的流程——選完檔案直接預覽，彈窗列出每一列的結果；
// 全部通過才能在彈窗內按「匯入」（有錯誤列整批不匯入）。匯入是合併：新增、更新有差異的欄位，不刪除既有資料。
import { useState } from 'react';
import { Alert, Button, Modal, Space, Spin, Table, Typography, message } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError } from '../../../api/client';
import {
  fetchHistorySummary,
  previewHistoryImport,
  runHistoryImport,
  type HistoryImportResult,
  type HistoryImportRow,
} from '../../../api/candidateHistory';
import { formatDateTime } from '../../../lib/format';

function uploadForm(file: File): FormData {
  const form = new FormData();
  form.append('file', file);
  return form;
}

function summaryText(preview: HistoryImportResult): string {
  const { errors, added, updated, unchanged, warnings } = preview.summary;
  if (errors > 0) return `${errors} 列有錯誤，整批不會匯入`;
  const parts = [
    added > 0 ? `新增 ${added} 列` : null,
    updated > 0 ? `更新 ${updated} 列` : null,
    unchanged > 0 ? `${unchanged} 列沒有變動` : null,
  ].filter((p): p is string => p !== null);
  const base = parts.length > 0 ? `可匯入：${parts.join('；')}` : '沒有需要寫入的資料';
  return warnings > 0 ? `${base}（${warnings} 列有提醒）` : base;
}

function canWrite(preview: HistoryImportResult): boolean {
  return preview.summary.errors === 0 && preview.summary.added + preview.summary.updated > 0;
}

const COLUMNS: ColumnsType<HistoryImportRow> = [
  { title: '列', dataIndex: 'row', width: 50 },
  { title: 'Email', render: (_, r) => r.data.email ?? '—', width: 170 },
  { title: '手機', render: (_, r) => r.data.phone ?? '—', width: 110 },
  { title: '姓名', render: (_, r) => r.data.name ?? '—', width: 90 },
  { title: '紀錄類型', render: (_, r) => r.data.kind ?? '—', width: 80 },
  { title: '起始日', render: (_, r) => r.data.start_on ?? '—', width: 100 },
  { title: '結束日', render: (_, r) => r.data.end_on ?? '—', width: 100 },
  { title: '職缺／職稱', render: (_, r) => r.data.job_title ?? '—', width: 140 },
  { title: '面試日期', render: (_, r) => r.data.interview_on ?? '—', width: 100 },
  { title: '結果', render: (_, r) => r.data.outcome ?? '—', width: 100 },
  { title: '黑名單', render: (_, r) => (r.data.blacklisted === 1 ? '是' : '否'), width: 70 },
  {
    title: '處理',
    key: 'action',
    width: 90,
    render: (_, r) => <Typography.Text type={r.action === '錯誤' ? 'danger' : undefined}>{r.action}</Typography.Text>,
  },
  {
    title: '說明',
    key: 'note',
    render: (_, r) => {
      if (r.error !== null) return <Typography.Text type="danger">{r.error}</Typography.Text>;
      const parts = [
        r.changes.length > 0 && r.action === '更新' ? `更新：${r.changes.join('、')}` : null,
        r.warning !== null ? r.warning : null,
      ].filter((p): p is string => p !== null);
      return parts.length > 0 ? <Typography.Text type="warning">{parts.join('；')}</Typography.Text> : '—';
    },
  },
];

export function HistoryImport() {
  const queryClient = useQueryClient();
  const summary = useQuery({ queryKey: ['admin', 'candidate-history'], queryFn: fetchHistorySummary });
  const [file, setFile] = useState<File | null>(null);
  const [inputKey, setInputKey] = useState(0); // 換 key 清空檔案欄位，同一個檔案才能再選一次
  const [preview, setPreview] = useState<HistoryImportResult | null>(null);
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
      setPreview(await previewHistoryImport(uploadForm(selected)));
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
      const result = await runHistoryImport(uploadForm(file));
      void message.success(`已新增 ${result.added ?? 0} 列、更新 ${result.updated ?? 0} 列歷史紀錄`);
      close();
      void queryClient.invalidateQueries({ queryKey: ['admin', 'candidate-history'] });
      void queryClient.invalidateQueries({ queryKey: ['resumes'] });
    } catch (e) {
      setImportError(e instanceof ApiError ? e.message : '匯入失敗');
    } finally {
      setImporting(false);
    }
  };

  return (
    <div style={{ border: '1px solid #e3e6eb', borderRadius: 8, padding: 16, marginBottom: 16, background: '#fff' }}>
      <Typography.Title level={5} style={{ marginTop: 0 }}>
        匯入歷史紀錄（Excel）
      </Typography.Title>
      <Typography.Text type="secondary">
        匯入是合併：找到同一筆就更新有變動的欄位，沒有的就新增；檔案中空白的欄位不會清掉既有資料，也不會刪除任何紀錄。
        黑名單只會加入，不會被匯入自動解除。
        {summary.data !== undefined
          ? ` 目前共 ${summary.data.rows} 列${summary.data.imported_at ? `，最後匯入 ${formatDateTime(summary.data.imported_at)}` : ''}。`
          : null}
      </Typography.Text>
      <Space wrap style={{ marginTop: 12 }}>
        <input
          key={inputKey}
          type="file"
          accept=".xlsx"
          aria-label="選擇歷史紀錄 Excel 檔"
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
          <Button
            key="import"
            type="primary"
            onClick={() => void runImport()}
            disabled={preview === null || !canWrite(preview)}
            loading={importing}
          >
            匯入
          </Button>,
        ]}
      >
        {preview !== null ? (
          <>
            <Alert
              type={preview.summary.errors > 0 ? 'warning' : canWrite(preview) ? 'success' : 'info'}
              showIcon
              message={summaryText(preview)}
            />
            {importError !== null ? <Alert type="error" showIcon message={importError} style={{ marginTop: 8 }} /> : null}
            <Table<HistoryImportRow>
              size="small"
              style={{ marginTop: 8 }}
              rowKey="row"
              pagination={{ pageSize: 10, hideOnSinglePage: true }}
              dataSource={preview.rows}
              columns={COLUMNS}
            />
          </>
        ) : null}
      </Modal>
    </div>
  );
}
