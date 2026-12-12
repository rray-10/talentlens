// P03 批次操作列：「已選 N 筆」「批次變更狀態 ▾」「批次封存」。勾選 ≥ 1 筆才顯示，用人主管不渲染（由頁面控制）。
import { useState } from 'react';
import { Button, Dropdown, Space, Tooltip, Typography } from 'antd';
import { ChevronDown } from 'lucide-react';
import { ApiError } from '../../api/client';
import { batchChangeResumeStatus, type BatchStatusResponse, type ResumeListItem } from '../../api/resumes';
import type { ResumeStatus } from '../../lib/constants';
import { BatchArchiveButton, WeiPendingButton } from './ActionSlots';
import { commonNextStatuses } from './statusFlow';

export interface BatchActionBarProps {
  selected: ResumeListItem[];
  /** 批次變更完成（含部分失敗） */
  onStatusChanged: (result: BatchStatusResponse, status: ResumeStatus) => void;
  /** 批次變更整個失敗（網路、權限等） */
  onStatusError: (message: string) => void;
  onArchived: (archivedCount: number) => void;
}

export function BatchActionBar({ selected, onStatusChanged, onStatusError, onArchived }: BatchActionBarProps) {
  const [submitting, setSubmitting] = useState(false);
  const options = commonNextStatuses(selected.map((item) => item.status));
  const noCommon = options.length === 0;

  const submit = async (status: ResumeStatus) => {
    setSubmitting(true);
    try {
      const result = await batchChangeResumeStatus(
        selected.map((item) => item.id),
        status,
      );
      onStatusChanged(result, status);
    } catch (error) {
      onStatusError(
        error instanceof ApiError && error.status === 403
          ? '你沒有權限執行此操作'
          : error instanceof Error
            ? error.message
            : '批次變更失敗',
      );
    } finally {
      setSubmitting(false);
    }
  };

  const statusButton = (
    <Button disabled={noCommon} loading={submitting}>
      <Space size={4}>
        批次變更狀態
        <ChevronDown size={14} aria-hidden />
      </Space>
    </Button>
  );

  return (
    <div
      role="region"
      aria-label="批次操作"
      style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 12 }}
    >
      <Typography.Text strong>已選 {selected.length} 筆</Typography.Text>
      {noCommon ? (
        <Tooltip title="所選履歷狀態不同，無共同可變更狀態">{statusButton}</Tooltip>
      ) : (
        // 選定後直接送出，不另跳確認
        <Dropdown
          trigger={['click']}
          disabled={submitting}
          menu={{
            items: options.map((status) => ({ key: status, label: status })),
            onClick: ({ key }) => void submit(key as ResumeStatus),
          }}
        >
          {statusButton}
        </Dropdown>
      )}
      <BatchArchiveButton resumeIds={selected.map((item) => item.id)} onDone={onArchived} />
      <WeiPendingButton label="匯出所選" />
    </div>
  );
}
