// P04 摘要：姓名、應徵職缺、配對結果、流程階段、結案狀態、轉介來源
import { Alert, Space, Tag, Typography } from 'antd';
import { Link } from 'react-router-dom';
import type { MatchResult, ResumeDetail, ResumeStage } from '../../api/resumes';
import { formatDateTime } from '../../lib/format';

function formatId(id: number): string {
  return String(id).padStart(4, '0');
}

export function matchTag(result: MatchResult) {
  const color = result === '符合' ? 'green' : result === '不符合' ? 'red' : 'gold';
  return <Tag color={color}>{result}</Tag>;
}

export function stageTag(stage: ResumeStage | null) {
  return stage === null ? <Tag>未進入流程</Tag> : <Tag color="blue">{stage}</Tag>;
}

export function ResumeSummary({ detail, search }: { detail: ResumeDetail; search: string }) {
  const r = detail.resume;
  return (
    <div style={{ marginBottom: 16 }}>
      {r.closed_at !== null ? (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message={`已結案（${r.close_reason ?? '—'}）`}
          description={`結案時間：${formatDateTime(r.closed_at)}。結案不改變配對結果與流程階段；要改流程請先還原。`}
        />
      ) : null}
      <Space size={12} wrap align="center">
        <Typography.Title level={3} style={{ margin: 0 }}>
          {r.name ?? '未解析'}
        </Typography.Title>
        {matchTag(r.match_result)}
        {stageTag(r.stage)}
        {r.origin === '轉介' ? <Tag color="purple">轉介來的</Tag> : null}
      </Space>
      <div style={{ marginTop: 6 }}>
        <Typography.Text type="secondary">
          應徵職缺：{r.job_title}　來源：{r.source ?? '—'}
        </Typography.Text>
      </div>
      {r.referred_from_id !== null && detail.referred_from !== null ? (
        <div style={{ marginTop: 6 }}>
          <Typography.Text type="secondary">
            轉介來源：
            {detail.referred_from.accessible ? (
              <Link to={`/resumes/${detail.referred_from.id}${search}`}>原履歷 #{formatId(detail.referred_from.id)}</Link>
            ) : (
              `原履歷 #${formatId(detail.referred_from.id)}（你沒有權限查看）`
            )}
          </Typography.Text>
        </div>
      ) : null}
    </div>
  );
}
