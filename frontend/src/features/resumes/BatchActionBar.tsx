// P03 批次列（線框）：已選 n 筆；批次變更狀態、批次結案、匯出所選。目前皆為開發中（停用）。
import { Button, Space, Typography } from 'antd';
import type { ResumeListItem } from '../../api/resumes';

export interface BatchActionBarProps {
  selected: ResumeListItem[];
}

export function BatchActionBar({ selected }: BatchActionBarProps) {
  return (
    <Space size={8} wrap style={{ marginBottom: 12 }}>
      <Typography.Text>已選 {selected.length} 筆</Typography.Text>
      <Button disabled title="批次變更狀態開發中">批次變更狀態</Button>
      <Button disabled title="批次結案開發中">批次結案</Button>
      <Button disabled title="匯出所選 開發中（wei）">匯出所選</Button>
    </Space>
  );
}
