// P04 摘要：姓名、應徵職缺、配對結果、流程階段、結案狀態、轉介來源
import { Space, Tag, Typography } from 'antd';
import { Link } from 'react-router-dom';
import type { MatchResult, ResumeDetail, ResumeStage } from '../../api/resumes';

function formatId(id: number): string {
  return String(id).padStart(4, '0');
}

/** 配對結果標籤；可轉介時再加「可轉介」；符合且職缺已關閉時加「職缺已關閉」（A15，只標示，不改結果） */
export function matchTag(result: MatchResult, referrable = false, jobClosed = false) {
  const color = result === '符合' ? 'green' : result === '不符合' ? 'red' : 'gold';
  return (
    <>
      <Tag color={color}>{result}</Tag>
      {referrable ? <Tag color="cyan">可轉介</Tag> : null}
      {result === '符合' && jobClosed ? <Tag color="orange">職缺已關閉</Tag> : null}
    </>
  );
}

export function stageTag(stage: ResumeStage | null) {
  return stage === null ? <Tag>未進入流程</Tag> : <Tag color="blue">{stage}</Tag>;
}

export function ResumeSummary({ detail, search }: { detail: ResumeDetail; search: string }) {
  const r = detail.resume;
  return (
    <div style={{ marginBottom: 16 }}>
      <Space size={12} wrap align="center">
        <Typography.Title level={3} style={{ margin: 0 }}>
          {r.name ?? '未解析'}
        </Typography.Title>
        {/* 已結案：只顯示結案與原因，其他狀態標籤隱藏；還原後才會再顯示 */}
        {r.closed_at !== null ? (
          <>
            <Tag color="red">已結案</Tag>
            <Tag color="default">{r.close_reason ?? '—'}</Tag>
          </>
        ) : (
          <>
            {matchTag(r.match_result, detail.referrable, detail.job_closed)}
            {stageTag(r.stage)}
          </>
        )}
        {r.origin === '轉介' ? <Tag color="purple">經由轉介</Tag> : null}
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
