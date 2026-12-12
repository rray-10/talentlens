// 開發用：解析紀錄檢視頁（時間、解析器、AI 模型、耗時、結果）。只給系統管理員。
// 測試用，上線前移除：刪除本檔、api/devParseLog.ts、app/routeConfig.ts 與 routes.tsx 中的 devParseLog，見 README。
import { Alert, Table, Typography } from 'antd';
import { useQuery } from '@tanstack/react-query';
import { fetchParseRuns, type ParseRunItem } from '../../../api/devParseLog';
import { PageHeader } from '../../../components/PageHeader';
import { formatDateTime } from '../../../lib/format';

export function DevParseLogPage() {
  const query = useQuery({ queryKey: ['dev', 'parse-runs'], queryFn: fetchParseRuns, refetchInterval: 5000 });
  return (
    <>
      <PageHeader title="解析紀錄（開發用）" />
      <Alert type="warning" showIcon style={{ marginBottom: 12 }} message="測試用頁面，上線前移除（見 README「開發用：解析紀錄」）。每 5 秒更新。" />
      <Table<ParseRunItem>
        size="small"
        rowKey="id"
        loading={query.isPending}
        dataSource={query.data?.items ?? []}
        pagination={{ pageSize: 50 }}
        columns={[
          { key: 'time', title: '時間', width: 170, render: (_, r) => formatDateTime(r.created_at) },
          { key: 'parser', title: '解析器', width: 120, render: (_, r) => r.parser ?? '—' },
          { key: 'provider', title: 'AI 供應者', width: 110, render: (_, r) => r.ai_provider ?? '未使用' },
          { key: 'model', title: 'AI 模型', width: 200, render: (_, r) => r.ai_model ?? '—' },
          { key: 'ms', title: '耗時（ms）', width: 110, align: 'right', render: (_, r) => r.duration_ms },
          { key: 'outcome', title: '結果', width: 120, render: (_, r) => r.outcome },
          { key: 'fields', title: '欄位數', width: 90, align: 'right', render: (_, r) => r.fields_filled ?? '—' },
          { key: 'resume', title: '履歷', width: 90, render: (_, r) => (r.resume_id !== null ? `#${r.resume_id}` : '—') },
          {
            key: 'error',
            title: '錯誤',
            render: (_, r) => (r.error ? <Typography.Text type="danger">{r.error}</Typography.Text> : '—'),
          },
        ]}
      />
    </>
  );
}
