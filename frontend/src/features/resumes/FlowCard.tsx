// P04 流程：長條時間軸（待聯繫 → 已聯繫 → 已安排面試 → 結案）、更換流程、結案、還原、人工審核
import { Button, Dropdown, Input, Modal, Select, Space, Tag, Typography } from 'antd';
import type { MenuProps } from 'antd';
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
  type StageEntry,
} from '../../api/resumes';
import { ApiError } from '../../api/client';
import { formatDateTime } from '../../lib/format';

type Dialog = { kind: 'stage'; stage: ResumeStage } | { kind: 'close' } | { kind: 'review' } | null;

// 最後一段是「結案」：錄取或未錄取都會結案，時間與原因顯示在段落下方
const SEGMENTS: { label: string; stages: ResumeStage[] }[] = [
  { label: '待聯繫', stages: ['待聯繫'] },
  { label: '已聯繫', stages: ['已聯繫'] },
  { label: '已安排面試', stages: ['已安排面試'] },
  { label: '結案', stages: ['錄取', '未錄取'] },
];
const CLOSE_INDEX = SEGMENTS.length - 1;
const OPEN_ORDER: Partial<Record<ResumeStage, number>> = { 待聯繫: 0, 已聯繫: 1, 已安排面試: 2 };

function errorText(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) return '你沒有權限執行此操作';
  return error instanceof Error ? error.message : '操作失敗';
}

function isBackward(from: ResumeStage, to: ResumeStage): boolean {
  const a = OPEN_ORDER[from];
  const b = OPEN_ORDER[to];
  return a !== undefined && b !== undefined && b < a;
}

/** 同一段有多個階段時，取實際進入的那一個（最近一次）的進入時間 */
function enteredAt(timeline: StageEntry[], stages: ResumeStage[]): string | null {
  const entries = timeline.filter((t) => stages.includes(t.stage) && t.entered_at !== null);
  const latest = entries.sort((a, b) => (b.entered_at ?? '').localeCompare(a.entered_at ?? ''))[0];
  return latest?.entered_at ?? null;
}

function Segment({ label, state, lines, closed }: {
  label: string;
  /** 已結案：整條流程灰階，段落之間用白線分開 */
  closed: boolean;
  /** 相對於目前階段：done 已經過、current 目前、future 尚未到達 */
  state: 'done' | 'current' | 'future';
  /** 段落下方的文字（時間、原因）；沒有時留白保持等高 */
  lines: string[];
}) {
  // 完成的階段反灰（像是已經過的）；目前位置藍色；尚未到達不上色
  const palette =
    state === 'current'
      ? { background: '#1d4ed8', color: '#fff' }
      : state === 'done'
        ? { background: '#e5e7eb', color: '#6b7280' }
        : closed
          ? { background: '#f3f4f6', color: '#b0b6c0' }
          : { background: '#fff', color: '#9aa3af' };
  const shown = lines.length > 0 ? lines : ['\u00a0'];
  return (
    <div
      style={{
        flex: 1,
        padding: '10px 8px',
        textAlign: 'center',
        borderRight: closed ? '3px solid #fff' : '1px solid #e3e6eb',
        minWidth: 0,
        ...palette,
      }}
    >
      <div style={{ fontWeight: 600 }}>{label}</div>
      {shown.map((line, i) => (
        <div key={i} style={{ fontSize: 12, opacity: 0.9 }}>
          {line}
        </div>
      ))}
    </div>
  );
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

  const closeDialog = () => {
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
      if (note.trim() === '') throw new Error('請填寫判定理由');
      return reviewResumeMatch(r.id, '符合', note.trim());
    },
    onSuccess: (result) => {
      closeDialog();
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

  const menu: MenuProps = {
    items: detail.allowed_stages.map((s) => ({
      key: s,
      label: s === '未錄取' || s === '錄取' ? `${s}（會同時結案）` : s,
      onClick: () => setDialog({ kind: 'stage', stage: s }),
    })),
  };

  // 右上角：已結案顯示紅色標籤與還原；未結案且符合者才有更換流程與結案
  const headerAction =
    r.closed_at !== null ? (
      <Space size={8}>
        <Tag color="red">已結案</Tag>
        {detail.can_restore ? (
          <Button size="small" loading={restore.isPending} onClick={() => restore.mutate()}>
            還原
          </Button>
        ) : null}
      </Space>
    ) : r.match_result === '符合' ? (
      <Space size={8}>
        {detail.allowed_stages.length > 0 ? (
          <Dropdown menu={menu} trigger={['click']}>
            <Button size="small">更換流程</Button>
          </Dropdown>
        ) : null}
        {detail.can_close ? (
          <Button size="small" danger onClick={() => setDialog({ kind: 'close' })}>
            結案
          </Button>
        ) : null}
      </Space>
    ) : null;

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 8, minHeight: 24 }}>{headerAction}</div>

      {r.match_result === '待確認' && r.closed_at === null ? (
        <Space direction="vertical" size={8} style={{ width: '100%', marginBottom: 8 }}>
          <Typography.Text type="secondary">待人工審核後才能進入流程；條件審核請見上方「媒合結果」。</Typography.Text>
          {detail.match_results.length === 0 ? (
            <Button size="small" type="primary" disabled={r.closed_at !== null} onClick={() => setDialog({ kind: 'review' })}>
              人工審核
            </Button>
          ) : null}
        </Space>
      ) : null}
      {r.match_result === '不符合' && r.closed_at === null ? (
        <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 8 }}>
          不符合者不進入流程，只能建立轉介或結案。
        </Typography.Text>
      ) : null}
      <div style={{ display: 'flex', border: '1px solid #e3e6eb', borderRadius: 8, overflow: 'hidden', opacity: r.match_result === '符合' ? 1 : 0.6 }}>
        {SEGMENTS.map((seg, index) => {
          const stageIndex = r.stage === null ? -1 : SEGMENTS.findIndex((x) => x.stages.includes(r.stage as ResumeStage));
          let state: 'done' | 'current' | 'future';
          if (r.closed_at !== null) {
            // 已結案：整條流程反灰；到達過的階段深一點，未到達的淺一點，段落之間留白線保留階段感
            state = index === CLOSE_INDEX || index <= stageIndex ? 'done' : 'future';
          } else if (stageIndex < 0) {
            state = 'future';
          } else {
            state = index === stageIndex ? 'current' : index < stageIndex ? 'done' : 'future';
          }
          let lines: string[] = [];
          if (state !== 'future') {
            if (index === CLOSE_INDEX) {
              lines = r.closed_at !== null ? [formatDateTime(r.closed_at), r.close_reason ?? '—'] : [];
            } else {
              const at = enteredAt(detail.stage_timeline, seg.stages);
              lines = at === null ? [] : [formatDateTime(at)];
            }
          }
          return <Segment key={seg.label} label={seg.label} state={state} lines={lines} closed={r.closed_at !== null} />;
        })}
      </div>

      {r.match_result === '符合' ? (
        <Typography.Text type="secondary" style={{ display: 'block', marginTop: 8, fontSize: 12 }}>
          可以往返待聯繫、已聯繫、已安排面試；改為錄取或未錄取會同時結案。往回移動需要填寫原因。
          <br />
          本系統的「結案」僅表示此履歷在本系統中無須再追蹤；目前流程追蹤至錄取階段，不代表人資實際招募流程已結束或已完成報到。
        </Typography.Text>
      ) : null}

      <Modal
        open={dialog !== null}
        title={dialogTitle(dialog)}
        onCancel={closeDialog}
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
        {dialog?.kind === 'stage' && (dialog.stage === '錄取' || dialog.stage === '未錄取') ? (
          <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 12 }}>
            設為「{dialog.stage}」會同時結案（結案原因：{dialog.stage === '錄取' ? '已錄取' : '未錄取'}）。
          </Typography.Text>
        ) : null}
        <Input.TextArea
          rows={3}
          maxLength={500}
          showCount
          placeholder={dialog?.kind === 'review' ? '判定理由（必填）' : needsNote ? '往回移動的原因（必填）' : '備註（選填）'}
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </Modal>
    </>
  );
}

function dialogTitle(dialog: Dialog): string {
  if (dialog === null) return '';
  if (dialog.kind === 'stage') return `改為「${dialog.stage}」`;
  if (dialog.kind === 'close') return '結案';
  return '人工審核';
}
