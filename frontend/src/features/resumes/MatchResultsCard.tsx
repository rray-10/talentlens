// P04 媒合結果：每個條件的判定、理由與引用段落。待確認的條件可以逐條審核（理由必填），
// 上方列出目前需要人工審核的條件數量。提醒只標示，不扣分、不淘汰。
import { useState } from 'react';
import { Alert, Button, Input, Modal, Radio, Space, Table, Tag, Typography } from 'antd';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ApiError } from '../../api/client';
import { reviewResumeCondition, type MatchResultItem, type ReminderItem } from '../../api/resumes';

const VERDICT_COLOR: Record<MatchResultItem['verdict'], string> = { 符合: 'green', 不符合: 'red', 待確認: 'gold' };

function errorText(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) return '你沒有權限執行此操作';
  return error instanceof Error ? error.message : '操作失敗';
}

export function MatchResultsCard({
  resumeId,
  results,
  reminders,
  canReview,
  onDone,
  onError,
}: {
  resumeId: number;
  results: MatchResultItem[];
  reminders: ReminderItem[];
  canReview: boolean;
  onDone: (text: string) => void;
  onError: (text: string) => void;
}) {
  const queryClient = useQueryClient();
  const [target, setTarget] = useState<MatchResultItem | null>(null);
  const [verdict, setVerdict] = useState<'符合' | '不符合'>('符合');
  const [reason, setReason] = useState('');
  const pending = results.filter((r) => r.verdict === '待確認');

  const review = useMutation({
    mutationFn: () => {
      if (target === null || target.condition_id === null) throw new Error('找不到條件');
      return reviewResumeCondition(resumeId, target.condition_id, verdict, reason.trim());
    },
    onSuccess: (result) => {
      setTarget(null);
      setReason('');
      onDone(
        result.match_result === '待確認'
          ? `已審核，尚有 ${result.pending_conditions} 個條件待確認`
          : `已審核，整體結果：${result.match_result}`,
      );
      void queryClient.invalidateQueries({ queryKey: ['resumes'] });
    },
    onError: (error) => onError(errorText(error)),
  });

  return (
    <>
      {pending.length > 0 ? (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 12 }}
          message={`需要人工審核的條件：${pending.length} 項`}
          description="待確認的條件請逐一審核；所有必要條件都判定後，履歷的配對結果才會更新。"
        />
      ) : null}
      {results.length === 0 ? (
        <Typography.Text type="secondary">
          尚未判定：這個職缺還沒有條件，或履歷已經進入流程。
        </Typography.Text>
      ) : (
        <Table<MatchResultItem>
          size="small"
          pagination={false}
          dataSource={results}
          rowKey={(row) => `${row.type}-${row.kind}-${row.condition}`}
          columns={[
            { title: '類型', dataIndex: 'type', width: 70 },
            { title: '條件', dataIndex: 'condition' },
            {
              title: '判定',
              dataIndex: 'verdict',
              width: 180,
              render: (v: MatchResultItem['verdict'], row) => (
                <Space size={4} wrap={false}>
                  <Tag color={VERDICT_COLOR[v]}>{v}</Tag>
                  {row.is_manual ? <Tag>人工審核</Tag> : null}
                </Space>
              ),
            },
            { title: '理由', dataIndex: 'reason' },
            { title: '引用段落', dataIndex: 'evidence', render: (v: string | null) => v ?? '—' },
            {
              title: '',
              key: 'action',
              width: 90,
              render: (_, row) =>
                canReview && row.verdict === '待確認' && row.condition_id !== null ? (
                  <Button
                    size="small"
                    onClick={() => {
                      setTarget(row);
                      setVerdict('符合');
                      setReason('');
                    }}
                  >
                    審核
                  </Button>
                ) : null,
            },
          ]}
        />
      )}
      {reminders.length > 0 ? (
        <div style={{ marginTop: 12 }}>
          <Typography.Text type="secondary">提醒（只標示，不扣分、不淘汰）：</Typography.Text>
          <div style={{ marginTop: 6 }}>
            {reminders.map((x) => (
              <Tag key={x.kind} color="default" title={x.evidence ?? undefined}>
                {x.kind}：{x.detail}
              </Tag>
            ))}
          </div>
        </div>
      ) : null}

      <Modal
        open={target !== null}
        title={target === null ? '' : `審核條件：${target.condition}`}
        onCancel={() => setTarget(null)}
        onOk={() => review.mutate()}
        okText="確認"
        cancelText="取消"
        okButtonProps={{ disabled: reason.trim() === '', loading: review.isPending }}
        destroyOnHidden
      >
        <Space direction="vertical" size={12} style={{ width: '100%' }}>
          <Radio.Group value={verdict} onChange={(e) => setVerdict(e.target.value)}>
            <Radio value="符合">符合</Radio>
            <Radio value="不符合">不符合</Radio>
          </Radio.Group>
          <Input.TextArea
            rows={3}
            maxLength={500}
            showCount
            placeholder="判定理由（必填）"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </Space>
      </Modal>
    </>
  );
}
