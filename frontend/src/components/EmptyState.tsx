// 空狀態：例如「沒有符合條件的履歷」，有篩選時可放「清除篩選」
import type { ReactNode } from 'react';
import { Empty } from 'antd';

export interface EmptyStateProps {
  description: string;
  action?: ReactNode;
}

export function EmptyState({ description, action }: EmptyStateProps) {
  return (
    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={description}>
      {action}
    </Empty>
  );
}
