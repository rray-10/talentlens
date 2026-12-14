// P04 轉介（依線框）：可轉介的職缺直接列在表格上（有幾筆呈現幾筆）。
// 「聯繫求職者」為一顆按鈕：彈窗內選擇要聯繫的職缺（只有一筆時預設該職缺），記錄管道與結果，結果即轉介狀態。
// 求職者同意後「轉介」才可按（建立目標職缺的新履歷，原履歷結案為已轉介，並跳到新履歷）。
// 還沒有轉介紀錄的職缺，第一次聯繫時才建立紀錄。聯繫紀錄僅人資可見。
import { useState } from 'react';
import { Button, Input, Modal, Select, Space, Table, Tag, Typography } from 'antd';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import {
  CONTACT_CHANNEL_OPTIONS,
  CONTACT_RESULT_OPTIONS,
  addReferralContact,
  convertReferral,
  createReferral,
  type ContactChannel,
  type ContactResult,
  type ReferralFit,
  type ReferralItem,
} from '../../api/resumes';
import { ApiError } from '../../api/client';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { formatDateTime } from '../../lib/format';

const STATUS_COLOR: Record<ReferralItem['status'], string> = {
  未回覆: 'gold',
  求職者婉拒: 'red',
  求職者同意: 'green',
};

function errorText(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) return '你沒有權限執行此操作';
  return error instanceof Error ? error.message : '操作失敗';
}

/** 線框的「必要 2/2 通過・加分 1/1」 */
function fitText(fit: ReferralFit): string {
  const required = `必要 ${fit.required_pass}/${fit.required_total} 通過`;
  return fit.preferred_total > 0 ? `${required}・加分 ${fit.preferred_pass}/${fit.preferred_total}` : required;
}

/** 列的識別（尚未建立紀錄的職缺以職缺 id 識別） */
function rowKey(row: ReferralItem): string {
  return row.id !== null ? `r-${row.id}` : `j-${row.target_job_id}`;
}

/** 取得轉介紀錄的 id；還沒有紀錄的職缺在這裡建立 */
async function ensureReferralId(resumeId: number, row: ReferralItem): Promise<number> {
  if (row.id !== null) return row.id;
  const created = await createReferral(resumeId, row.target_job_id);
  return created.id;
}

export function ReferralCard({
  resumeId,
  referrals,
  canEdit,
  onDone,
  onError,
}: {
  resumeId: number;
  referrals: ReferralItem[];
  canEdit: boolean;
  onDone: (text: string) => void;
  onError: (text: string) => void;
}) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [contactOpen, setContactOpen] = useState(false);
  const [contactKey, setContactKey] = useState<string | null>(null);
  const [convertOf, setConvertOf] = useState<ReferralItem | null>(null);
  const [channel, setChannel] = useState<ContactChannel>('電話');
  const [result, setResult] = useState<ContactResult>('未回覆');
  const [note, setNote] = useState('');

  // 還沒轉介成立的職缺才可以聯繫
  const contactable = referrals.filter((row) => row.converted_resume_id === null);

  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['resumes'] });

  const openContact = () => {
    // 只有一筆時預設該職缺；多筆時由人資選擇
    setContactKey(contactable.length === 1 && contactable[0] !== undefined ? rowKey(contactable[0]) : null);
    setChannel('電話');
    setResult('未回覆');
    setNote('');
    setContactOpen(true);
  };

  const closeContact = () => {
    setContactOpen(false);
    setNote('');
  };

  const contact = useMutation({
    mutationFn: async () => {
      const target = contactable.find((row) => rowKey(row) === contactKey);
      if (target === undefined) throw new Error('請選擇要聯繫的職缺');
      const referralId = await ensureReferralId(resumeId, target);
      return addReferralContact(resumeId, referralId, {
        channel,
        result,
        note: note.trim() === '' ? null : note.trim(),
      });
    },
    onSuccess: () => {
      closeContact();
      onDone('已記錄聯繫求職者');
      refresh();
    },
    onError: (error) => onError(errorText(error)),
  });

  const convert = useMutation({
    mutationFn: (referralId: number) => convertReferral(resumeId, referralId),
    onSuccess: (res) => {
      setConvertOf(null);
      onDone(`轉介成立：已建立目標職缺的新履歷 #${res.converted_resume_id}，原履歷已結案（已轉介）`);
      refresh();
      // 轉介成立後直接跳到新的履歷
      navigate(`/resumes/${res.converted_resume_id}`);
    },
    onError: (error) => {
      setConvertOf(null);
      onError(errorText(error));
    },
  });

  const acceptedOpen = referrals.find(
    (ref) => ref.id !== null && ref.status === '求職者同意' && ref.converted_resume_id === null,
  );

  return (
    <>
      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginBottom: 8 }}>
        {canEdit ? (
          <Button disabled={contactable.length === 0} onClick={openContact}>
            聯繫求職者
          </Button>
        ) : null}
        {canEdit ? (
          <Button type="primary" disabled={acceptedOpen === undefined} onClick={() => setConvertOf(acceptedOpen ?? null)}>
            轉介
          </Button>
        ) : null}
      </div>

      {referrals.length === 0 ? (
        <Typography.Text type="secondary">此履歷目前沒有可轉介的職缺。</Typography.Text>
      ) : (
        <Table<ReferralItem>
          size="small"
          pagination={false}
          dataSource={referrals}
          rowKey={rowKey}
          columns={[
            {
              title: '目標職缺',
              dataIndex: 'target_job',
              width: 240,
              render: (v: string, row) => (
                <div>
                  <div>{v}</div>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>{fitText(row.fit)}</Typography.Text>
                </div>
              ),
            },
            {
              title: '狀態',
              dataIndex: 'status',
              width: 200,
              render: (v: ReferralItem['status'], row) => (
                <Space size={6} wrap>
                  <Tag color={STATUS_COLOR[v]}>{v}</Tag>
                  {row.converted_resume_id !== null ? (
                    <Link to={`/resumes/${row.converted_resume_id}`}>已轉介 · 新履歷 #{row.converted_resume_id}</Link>
                  ) : null}
                </Space>
              ),
            },
            {
              title: '最近聯繫',
              key: 'last',
              width: 300,
              render: (_, row) => {
                const last = row.contacts[0];
                return last === undefined
                  ? null
                  : `${formatDateTime(last.contacted_at)} ${last.channel}・${last.result}`;
              },
            },
          ]}
        />
      )}
      {referrals.length > 0 ? (
        <Typography.Text type="secondary" style={{ display: 'block', marginTop: 8, fontSize: 12 }}>
          聯繫求職者並記錄結果（未回覆、求職者婉拒、求職者同意），狀態會隨之更新；同意後「轉介」才可按。
        </Typography.Text>
      ) : null}

      <Modal
        open={contactOpen}
        title="聯繫求職者"
        okText="記錄"
        cancelText="取消"
        onCancel={closeContact}
        onOk={() => contact.mutate()}
        okButtonProps={{ disabled: contactKey === null, loading: contact.isPending }}
        maskClosable={false}
        destroyOnHidden
      >
        <Space direction="vertical" style={{ width: '100%' }} size={12}>
          <Space direction="vertical" style={{ width: '100%' }} size={4}>
            <Typography.Text>應徵職缺</Typography.Text>
            <Select<string>
              style={{ width: '100%' }}
              placeholder="選擇要聯繫的職缺"
              value={contactKey ?? undefined}
              onChange={(v) => setContactKey(v)}
              options={contactable.map((row) => ({ value: rowKey(row), label: row.target_job }))}
            />
          </Space>
          <Space size={8}>
            <Typography.Text>管道</Typography.Text>
            <Select<ContactChannel>
              style={{ width: 120 }}
              value={channel}
              onChange={setChannel}
              options={CONTACT_CHANNEL_OPTIONS.map((v) => ({ value: v, label: v }))}
            />
            <Typography.Text>結果</Typography.Text>
            <Select<ContactResult>
              style={{ width: 150 }}
              value={result}
              onChange={setResult}
              options={CONTACT_RESULT_OPTIONS.map((v) => ({ value: v, label: v }))}
            />
          </Space>
          <Input.TextArea
            rows={3}
            maxLength={500}
            showCount
            placeholder="備註（選填）"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            這次的結果會成為該職缺轉介的目前狀態；之後再聯繫，會以最新一次的結果為準。
          </Typography.Text>
        </Space>
      </Modal>

      <ConfirmDialog
        open={convertOf !== null}
        title="轉介成立"
        content="會在目標職缺建立新履歷，並把這份履歷結案為「已轉介」。"
        confirmText="轉介"
        onConfirm={() => {
          if (convertOf?.id != null) convert.mutate(convertOf.id);
        }}
        onCancel={() => setConvertOf(null)}
      />
    </>
  );
}
