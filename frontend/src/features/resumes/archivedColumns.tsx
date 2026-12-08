// P05 已封存列表的額外欄位：封存時間、封存原因、操作（還原；僅系統管理員可永久刪除）
import { useState } from 'react';
import { Button, Popconfirm, Space, message, type TableColumnsType } from 'antd';
import { useMutation } from '@tanstack/react-query';
import { ApiError } from '../../api/client';
import { permanentDeleteResume, restoreResume, type ResumeListItem } from '../../api/resumes';
import { EMPTY_TEXT, formatDateTime } from '../../lib/format';
import { PermanentDeleteModal } from './PermanentDeleteModal';

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

interface ArchivedRowActionsProps {
  item: ResumeListItem;
  canPermanentDelete: boolean;
  /** 還原或永久刪除成功後呼叫，頁面會重新查詢 */
  onChanged: () => void;
}

function ArchivedRowActions({ item, canPermanentDelete, onChanged }: ArchivedRowActionsProps) {
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteError, setDeleteError] = useState<string | undefined>(undefined);

  const restore = useMutation({
    mutationFn: () => restoreResume(item.id),
    onSuccess: () => {
      message.success('已還原');
      onChanged();
    },
    onError: (error) => message.error(errorText(error, '還原失敗，請稍後再試')),
  });

  const remove = useMutation({
    mutationFn: () => permanentDeleteResume(item.id),
    onSuccess: (result) => {
      setDeleteOpen(false);
      setDeleteError(undefined);
      if (result.files_failed > 0) {
        message.warning(`已永久刪除，但有 ${result.files_failed} 個檔案無法刪除，請通知系統管理員檢查`);
      } else {
        message.success('已永久刪除');
      }
      onChanged();
    },
    onError: (error) => setDeleteError(errorText(error, '永久刪除失敗，請稍後再試')),
  });

  return (
    <Space size={8}>
      <Popconfirm
        title="還原這份履歷？"
        description="還原後會回到履歷列表，狀態維持封存前的狀態。"
        okText="還原"
        cancelText="取消"
        onConfirm={() => restore.mutate()}
        disabled={restore.isPending}
      >
        <Button size="small" loading={restore.isPending}>
          還原
        </Button>
      </Popconfirm>
      {canPermanentDelete ? (
        <Button
          size="small"
          danger
          onClick={() => {
            setDeleteError(undefined);
            setDeleteOpen(true);
          }}
        >
          永久刪除
        </Button>
      ) : null}
      {canPermanentDelete ? (
        <PermanentDeleteModal
          open={deleteOpen}
          resumeName={item.name ?? '未解析'}
          submitting={remove.isPending}
          errorMessage={deleteError}
          onConfirm={() => remove.mutate()}
          onCancel={() => setDeleteOpen(false)}
        />
      ) : null}
    </Space>
  );
}

/** 額外欄位：封存時間、封存原因、操作。canPermanentDelete 只影響畫面，後端仍會檢查 */
export function archivedColumns({
  canPermanentDelete,
  onChanged,
}: {
  canPermanentDelete: boolean;
  onChanged: () => void;
}): TableColumnsType<ResumeListItem> {
  return [
    {
      key: 'archived_at',
      title: '封存時間',
      width: 150,
      render: (_value, item) => (item.archived_at ? formatDateTime(item.archived_at) : EMPTY_TEXT),
    },
    {
      key: 'archive_reason',
      title: '封存原因',
      width: 120,
      render: (_value, item) => item.archive_reason ?? EMPTY_TEXT,
    },
    {
      key: 'actions',
      title: '操作',
      width: canPermanentDelete ? 200 : 100,
      fixed: 'right',
      render: (_value, item) => (
        <ArchivedRowActions item={item} canPermanentDelete={canPermanentDelete} onChanged={onChanged} />
      ),
    },
  ];
}
