// 重新匯入時被保留的值：這些欄位已由人資人工修改，匯入的值沒有覆蓋。人資可以選擇「執意覆蓋」。
import { Alert, Button, Popconfirm, Space, Typography, message } from 'antd';
import { useQueryClient } from '@tanstack/react-query';
import { applyImportConflict, type ImportConflict } from '../../api/resumes';
import { ApiError } from '../../api/client';
import { FIELD_LABELS } from './resumeFields';

function valueText(value: unknown): string {
  if (value === null || value === undefined || value === '') return '（空白）';
  if (Array.isArray(value)) {
    if (value.every((v) => typeof v === 'string')) return value.join('、');
    return `${value.length} 筆`;
  }
  return String(value);
}

export function ImportConflictAlert({ resumeId, conflicts }: { resumeId: number; conflicts: ImportConflict[] }) {
  const queryClient = useQueryClient();

  const overwrite = async (field: string) => {
    try {
      await applyImportConflict(resumeId, field);
      void message.success(`已覆蓋「${FIELD_LABELS[field] ?? field}」`);
      void queryClient.invalidateQueries({ queryKey: ['resumes'] });
    } catch (e) {
      void message.error(e instanceof ApiError ? e.message : '覆蓋失敗');
    }
  };

  return (
    <Alert
      type="warning"
      showIcon
      style={{ marginBottom: 16 }}
      message={`重新匯入時有 ${conflicts.length} 個欄位未覆蓋（人工修改過）`}
      description={
        <Space direction="vertical" size={6} style={{ width: '100%' }}>
          <Typography.Text>以下是匯入檔中的值，目前保留的是人資修改後的內容。</Typography.Text>
          {conflicts.map((c) => (
            <Space key={c.field} wrap>
              <Typography.Text strong>{FIELD_LABELS[c.field] ?? c.field}</Typography.Text>
              <Typography.Text type="secondary">匯入的值：{valueText(c.value)}</Typography.Text>
              <Popconfirm
                title="以匯入的值覆蓋目前的內容？"
                description="覆蓋後，這個欄位會改回由匯入管理，人工修改的內容會被取代。"
                okText="執意覆蓋"
                cancelText="取消"
                onConfirm={() => void overwrite(c.field)}
              >
                <Button size="small" danger>執意覆蓋</Button>
              </Popconfirm>
            </Space>
          ))}
        </Space>
      }
    />
  );
}
