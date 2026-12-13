// P04 履歷詳情：進頁呼叫詳情 API（後端同時檢查權限並標為已讀）；無權 403 → P09，不存在 404 → P10。
// 網址上的 query string 沿用列表的條件：返回列表、上一份／下一份都用它。
import { Button, Card, Space, Typography, message } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { ApiError } from '../../api/client';
import {
  fetchResumeDetail,
  fetchResumeNeighbors,
  markResumeEmailsRead,
  type ResumeDetail,
} from '../../api/resumes';
import { ErrorPanel } from '../../components/ErrorPanel';
import { LoadingBlock } from '../../components/LoadingBlock';
import { DeliveriesCard } from '../../features/resumes/DeliveriesCard';
import { FlowCard } from '../../features/resumes/FlowCard';
import { HistoryPanel } from '../../features/resumes/HistoryPanel';
import { MatchResultsCard } from '../../features/resumes/MatchResultsCard';
import { NotesPanel } from '../../features/resumes/NotesPanel';
import { ParsedFields } from '../../features/resumes/ParsedFields';
import { ReferralCard } from '../../features/resumes/ReferralCard';
import { ResumeSummary } from '../../features/resumes/ResumeSummary';
import { SourceViewer } from '../../features/resumes/SourceViewer';
import { ForbiddenPage } from '../forbidden';
import { NotFoundPage } from '../not-found';

function parseId(raw: string | undefined): number | null {
  return raw !== undefined && /^\d+$/.test(raw) ? Number(raw) : null;
}

export function ResumeDetailPage() {
  const id = parseId(useParams().id);
  if (id === null) {
    return <NotFoundPage />;
  }
  // key：切換上一份／下一份時重設頁面狀態（分頁籤、備註輸入框等）
  return <ResumeDetailContent key={id} id={id} />;
}

function ResumeDetailContent({ id }: { id: number }) {
  const { search } = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [messageApi, messageHolder] = message.useMessage();

  const detailQuery = useQuery({
    queryKey: ['resumes', 'detail', id],
    queryFn: () => fetchResumeDetail(id),
    retry: (count, error) => !(error instanceof ApiError && [403, 404].includes(error.status)) && count < 2,
  });
  const neighborsQuery = useQuery({
    queryKey: ['resumes', 'neighbors', id, search],
    queryFn: () => fetchResumeNeighbors(id, search),
    enabled: detailQuery.isSuccess,
  });

  const reload = () => {
    void queryClient.invalidateQueries({ queryKey: ['resumes'] });
  };

  const emailsReadMutation = useMutation({
    mutationFn: () => markResumeEmailsRead(id),
    onSuccess: reload,
  });

  if (detailQuery.isPending) {
    return <LoadingBlock />;
  }
  if (detailQuery.isError) {
    const error = detailQuery.error;
    if (error instanceof ApiError && error.status === 403) {
      return <ForbiddenPage />;
    }
    if (error instanceof ApiError && error.status === 404) {
      return <NotFoundPage />;
    }
    return <ErrorPanel message={error.message} onRetry={() => void detailQuery.refetch()} />;
  }

  const detail = detailQuery.data;
  const backTo = `/resumes${search}`;
  const prevId = neighborsQuery.data?.prev_id ?? null;
  const nextId = neighborsQuery.data?.next_id ?? null;
  const r = detail.resume;
  const canReferralCandidate = r.match_result === '不符合' && r.closed_at === null;

  return (
    <>
      {messageHolder}
      {/* 頂部：返回與上一份、下一份 */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
        <Space size={16}>
          <Button icon={<ChevronLeft size={16} aria-hidden />} onClick={() => navigate(backTo)}>
            返回列表
          </Button>
          <Typography.Text type="secondary">履歷編號 {detail.resume.id}</Typography.Text>
        </Space>
        <Space>
          <Button
            icon={<ChevronLeft size={16} aria-hidden />}
            disabled={prevId === null}
            onClick={() => prevId !== null && navigate(`/resumes/${prevId}${search}`)}
          >
            上一份
          </Button>
          <Button disabled={nextId === null} onClick={() => nextId !== null && navigate(`/resumes/${nextId}${search}`)}>
            下一份
            <ChevronRight size={16} aria-hidden />
          </Button>
        </Space>
      </div>

      <ResumeSummary detail={detail} search={search} />

      {/* 上方：媒合結果（全寬） */}
      <Card title="媒合結果" size="small" style={{ marginBottom: 16 }}>
        <MatchResultsCard results={detail.match_results} reminders={detail.reminders} />
      </Card>

      {/* 下方：左右各半。左：履歷內容（依 ParsedFields 分組）；右：流程、轉介、投遞、紀錄、備註 */}
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)', gap: 16, alignItems: 'start' }}>
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Card title="履歷內容" size="small">
            <ParsedFields detail={detail} />
          </Card>
          <Card size="small">
            <SourceViewer
              resumeId={id}
              attachments={detail.attachments}
              emails={detail.emails}
              onOpenEmails={() => emailsReadMutation.mutate()}
            />
          </Card>
        </Space>
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Card title="流程" size="small">
            <FlowCard
              detail={detail}
              onDone={(text) => {
                void messageApi.success(text);
                reload();
              }}
              onError={(text) => void messageApi.error(text)}
            />
          </Card>
          <Card title="轉介" size="small">
            <ReferralCard referrals={detail.referrals} canEdit={detail.can_edit} eligible={canReferralCandidate} />
          </Card>
          <Card title="投遞紀錄" size="small">
            <DeliveriesCard deliveries={detail.deliveries} />
          </Card>
          <Card title="紀錄" size="small">
            <HistoryPanel history={detail.status_history} />
          </Card>
          {detail.notes !== null ? (
            <Card title="備註" size="small">
              <NotesPanel
                resumeId={id}
                notes={detail.notes}
                onAdded={(note) => {
                  // 新備註立刻出現在最上方，再背景重新載入
                  queryClient.setQueryData<ResumeDetail>(['resumes', 'detail', id], (old) =>
                    old === undefined || old.notes === null ? old : { ...old, notes: [note, ...old.notes] },
                  );
                  reload();
                }}
              />
            </Card>
          ) : null}
        </Space>
      </div>
    </>
  );
}
