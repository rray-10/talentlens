// 頁面標題與右側操作區
import type { ReactNode } from 'react';
import { Space, Typography } from 'antd';

export interface PageHeaderProps {
  title: string;
  extra?: ReactNode;
}

export function PageHeader({ title, extra }: PageHeaderProps) {
  return (
    <div
      style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        flexWrap: 'wrap',
        gap: 12,
        marginBottom: 16,
      }}
    >
      <Typography.Title level={1} className="tl-page-title">
        {title}
      </Typography.Title>
      {extra !== undefined && extra !== null ? <Space wrap>{extra}</Space> : null}
    </div>
  );
}
