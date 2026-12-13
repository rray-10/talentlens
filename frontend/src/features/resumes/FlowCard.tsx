// P04 流程：目前階段、改階段（往回需備註）、結案、還原、人工審核
import { Button, Input, Modal, Select, Space, Tag, Typography } from 'antd';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import {
  MANUAL_CLOSE_REASONS,
  changeResumeStage,
  closeResume,
  reviewResumeMatch,
  restoreResumeFlow,
  type FlowResult,
  type ManualCloseReason,
  type ResumeDetail,
  type ResumeStage,
} from '../../api/resumes';
import { ApiError } from '../../api/client';
import { formatDateTime } from '../../lib/format';
import { stageTag } from './ResumeSummary';

type Dialog =
  | { kind: 'stage'; stage: ResumeStage }
  | { kind: 'close' }
  | { kind: 'review' }
  | null;

function errorText(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) return '你沒有權限執行此操作';
  return error instanceof Error ? error.message : '操作失敗';
}

export function FlowCard({
  detail,
  onDone,
  onError,
}: {
  detail: ResumeDetail;
  onDone: (text: string) => void;
  onError: (text: string) => void;
}) {
  const r = detail.resume;
  const queryClient = useQueryClient();
  const [dialog, setDialog] = useState<Dialog>(null);
  const [note, setNote] = useState('');
  const [reason, setReason] = useState<ManualCloseReason | null>(null);

  const close = () => {
    setDialog(null);
    setNote('');
    setReason(null);
  };

  const mutation = useMutation({
    mutationFn: async (): Promise<FlowResult | null> => {
      if (dialog === null) return null;
      if (dialog.kind === 'stage') return changeResumeStage(r.id, dialog.stage, note.trim() || null);
      if (dialog.kind === 'close') {
        if (reason === null) throw new Error('請選擇結案原因');
        return closeResume(r.id, reason, note.trim() || null);
      }
      if (dialog.kind === 'review') {
        if (note.trim() === '') throw new Error('請填寫判定理由');
        return reviewResumeMatch(r.id, '符合', note.trim());
      }
      return null;
    },
    onSuccess: (result) => {
      close();
      if (result !== null) onDone(`已更新：${result.match_result}${result.stage ? `・${result.stage}` : ''}${result.closed ? '（已結案）' : ''}`);
      void queryClient.invalidateQueries({ queryKey: ['resumes'] });
    },
    onError: (error) => onError(errorText(error)),
  });

  const restore = useMutation({
    mutationFn: () => restoreResumeFlow(r.id),
    onSuccess: (result) => {
      onDone(`已還原：${result.match_result}${result.stage ? `・${result.stage}` : ''}`);
      void queryClient.invalidateQueries({ queryKey: ['resumes'] });
    },
    onError: (error) => onError(errorText(error)),
  });

  const needsNote = dialog?.kind === 'stage' && r.stage !== null && isBackward(r.stage, dialog.stage);
  const canSubmit =
    dialog === null ? false :
    dialog.kind === 'close' ? reason !== null :
    dialog.kind === 'review' ? note.trim() !== '' :
    !needsNote || note.trim() !== '';

  return (
    <>
      {r.match_result === '待確認' ? (
        <Space direction="vertical" size={8} style={{ width: '100%' }}>
          <Typography.Text type="secondary">待人工審核後才能進入流程。</Typography.Text>
          <Button size="small" type="primary" disabled={r.closed_at !== null} onClick={() => setDialog({ kind: 'review' })}>
            人工審核
          </Button>
        </Space>
      ) : r.match_result === '不符合' ? (
        <Typography.Text type="secondary">不符合者不進入流程，只能建立轉介或結案。</Typography.Text>
      ) : (
        <>
          <Space size={8} wrap>
            <Typography.Text>目前階段：</Typography.Text>
            {stageTag(r.stage)}
          </Space>
          {r.closed_at === null ? (
            <Space size={8} wrap style={{ marginTop: 8 }}>
              {detail.allowed_stages.map((s) => (
                <Button key={s} size="small" onClick={() => setDialog({ kind: 'stage', stage: s })}>
                  改為{s}
                </Button>
              ))}
            </Space>
          ) : null}
        </>
      )}

      <div style={{ marginTop: 12 }}>
        {r.closed_at !== null ? (
          <Space size={8} wrap>
            <Tag>已結案</Tag>
            <Typography.Text type="secondary">
              {formatDateTime(r.closed_at)}・{r.close_reason ?? '—'}
            </Typography.Text>
            {detail.can_restore ? (
              <Button size="small" loading={restore.isPending} onClick={() => restore.mutate()}>
                還原
              </Button>
            ) : null}
          </Space>
        ) : detail.can_close ? (
          <Button size="small" danger onClick={() => setDialog({ kind: 'close' })}>
            結案
          </Button>
        ) : null}
      </div>

      <Modal
        open={dialog !== null}
        title={dialogTitle(dialog)}
        onCancel={close}
        onOk={() => mutation.mutate()}
        okButtonProps={{ disabled: !canSubmit, loading: mutation.isPending }}
        okText="確認"
        cancelText="取消"
        destroyOnHidden
      >
        {dialog?.kind === 'close' ? (
          <Select<ManualCloseReason>
            placeholder="選擇結案原因"
            style={{ width: '100%', marginBottom: 12 }}
            value={reason ?? undefined}
            onChange={(v) => setReason(v)}
            options={MANUAL_CLOSE_REASONS.map((v) => ({ value: v, label: v }))}
          />
        ) : null}
        {dialog?.kind === 'stage' && dialog.stage === '錄取' ? (
          <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 12 }}>
            設為錄取會同時結案（結案原因：已錄取）。
          </Typography.Text>
        ) : null}
        {dialog?.kind === 'stage' && dialog.stage === '非錄取' ? (
          <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 12 }}>
            設為非錄取會同時結案（結案原因：非錄取）。
          </Typography.Text>
        ) : null}
        <Input.TextArea
          rows={3}
          maxLength={500}
          showCount
          placeholder={
            dialog?.kind === 'review' ? '判定理由（必填）' : needsNote ? '往回移動的原因（必填）' : '備註（選填）'
          }
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </Modal>
    </>
  );
}

const ORDER: Record<string, number> = { 待聯繫: 0, 已聯繫: 1, 已安排面試: 2 };
function isBackward(from: string, to: string): boolean {
  return from in ORDER && to in ORDER && ORDER[to] < ORDER[from];
}

function dialogTitle(dialog: Dialog): string {
  if (dialog === null) return '';
  if (dialog.kind === 'stage') return `改為「${dialog.stage}」`;
  if (dialog.kind === 'close') return '結案';
  return '人工審核';
}
