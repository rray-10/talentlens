// P04 Summary Header（姓名、職缺、狀態、標籤、完整度、封存橫幅）與 Action Bar（變更狀態、轉寄、封存／還原）
import { Alert, Select, Space, Tag, Typography } from 'antd';
import { Link } from 'react-router-dom';
import type { ResumeDetail } from '../../api/resumes';
import { StatusTag } from '../../components/StatusTag';
import type { ResumeStatus } from '../../lib/constants';
import { UNPARSED_TEXT, formatDateTime } from '../../lib/format';
import { ArchiveButton, ForwardButton, RestoreButton } from './ActionSlots';

function formatId(id: number): string {
  return String(id).padStart(4, '0');
}

export function ResumeSummary({ detail, search }: { detail: ResumeDetail; search: string }) {
  const r = detail.resume;
  return (
    <div style={{ marginBottom: 16 }}>
      {r.archived_at !== null ? (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 12 }}
          message={`已封存（${r.archive_reason ?? '—'}）`}
          description={`封存時間：${formatDateTime(r.archived_at)}`}
        />
      ) : null}
      <Space wrap size={[12, 8]} align="center">
        <Typography.Title level={2} style={{ margin: 0 }}>
          {r.name ?? <Typography.Text type="secondary">{UNPARSED_TEXT}</Typography.Text>}
        </Typography.Title>
        <Typography.Text>{r.job_title}</Typography.Text>
        <span>
          <Typography.Text type="secondary">狀態：</Typography.Text>
          <StatusTag status={r.status} />
        </span>
        {r.duplicate_of !== null ? (
          <Tag color="orange">
            重複投遞 →{' '}
            {detail.duplicate_accessible ? (
              <Link to={`/resumes/${r.duplicate_of}${search}`}>前一筆 #{formatId(r.duplicate_of)}</Link>
            ) : (
              `前一筆 #${formatId(r.duplicate_of)}`
            )}
          </Tag>
        ) : null}
        {r.parse_failed ? <Tag color="red">解析失敗</Tag> : null}
        {r.needs_manual_fill ? <Tag color="gold">待人工補填</Tag> : null}
        <Typography.Text type="secondary">
          履歷完整度：{r.completeness ?? UNPARSED_TEXT}
        </Typography.Text>
      </Space>
    </div>
  );
}

export interface ResumeActionBarProps {
  detail: ResumeDetail;
  changing: boolean;
  onChangeStatus: (status: ResumeStatus) => void;
  /** 轉寄、還原成功後重新載入 */
  onReload: () => void;
  /** 封存成功後導回列表 */
  onArchived: () => void;
}

/** 用人主管整個 Action Bar 不渲染（由頁面控制） */
export function ResumeActionBar({ detail, changing, onChangeStatus, onReload, onArchived }: ResumeActionBarProps) {
  const r = detail.resume;
  const archived = r.archived_at !== null;
  const options = detail.next_statuses;
  return (
    <Space wrap style={{ marginBottom: 16 }}>
      {/* 只列合法的下一個狀態（不含「已轉寄主管」）；選定即送出。結案或已封存時 disabled */}
      <Select<ResumeStatus>
        style={{ width: 180 }}
        placeholder={options.length === 0 ? '無可變更狀態' : '變更狀態'}
        value={null}
        disabled={options.length === 0}
        loading={changing}
        options={options.map((status) => ({ value: status, label: status }))}
        onChange={onChangeStatus}
        aria-label="變更狀態"
      />
      {archived ? (
        <RestoreButton resumeId={r.id} onDone={onReload} />
      ) : (
        <>
          <ForwardButton resumeId={r.id} onDone={onReload} />
          <ArchiveButton resumeId={r.id} onDone={onArchived} />
        </>
      )}
    </Space>
  );
}
