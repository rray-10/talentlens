// P04 履歷詳情：進頁呼叫詳情 API（後端同時檢查權限並標為已讀）；無權 403 → P09，不存在 404 → P10。
// 網址上的 query string 沿用列表的條件：返回列表、上一份／下一份都用它。
import { Button, Card, Space, Typography, message } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { ApiError } from '../../api/client';
import {
  changeResumeStatus,
  fetchResumeDetail,
  fetchResumeNeighbors,
  markResumeEmailsRead,
  type ResumeDetail,
} from '../../api/resumes';
import { ErrorPanel } from '../../components/ErrorPanel';
import { LoadingBlock } from '../../components/LoadingBlock';
import { HistoryPanel } from '../../features/resumes/HistoryPanel';
import { NotesPanel } from '../../features/resumes/NotesPanel';
import { ParsedFields } from '../../features/resumes/ParsedFields';
import { ResumeActionBar, ResumeSummary } from '../../features/resumes/ResumeSummary';
import { SourceViewer } from '../../features/resumes/SourceViewer';
import type { ResumeStatus } from '../../lib/constants';
import { ForbiddenPage } from '../forbidden';
import { NotFoundPage } from '../not-found';

function parseId(raw: string | undefined): number | null {
  return raw !== undefined && /^\d+$/.test(raw) ? Number(raw) : null;
}

function errorText(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) {
    return '你沒有權限執行此操作';
  }
  return error instanceof Error ? error.message : '操作失敗';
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

  const statusMutation = useMutation({
    mutationFn: (status: ResumeStatus) => changeResumeStatus(id, status),
    onSuccess: (result) => {
      void messageApi.success(`已變更為「${result.status}」`);
      reload();
    },
    onError: (error) => void messageApi.error(errorText(error)),
  });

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
  const archived = detail.resume.archived_at !== null;
  // 已封存的履歷回 P05 /archived；用人主管沒有 P05 權限，一律帶原條件回列表
  const backTo = archived && detail.can_edit ? '/archived' : `/resumes${search}`;
  const prevId = neighborsQuery.data?.prev_id ?? null;
  const nextId = neighborsQuery.data?.next_id ?? null;

  return (
    <>
      {messageHolder}
      {/* Top Bar */}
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
      {detail.can_edit ? (
        <ResumeActionBar
          detail={detail}
          changing={statusMutation.isPending}
          onChangeStatus={(status) => statusMutation.mutate(status)}
          onReload={reload}
          onArchived={() => {
            reload();
            navigate(`/resumes${search}`);
          }}
        />
      ) : null}

      <Space direction="vertical" size={16} style={{ width: '100%' }}>
        <Card title="解析欄位" size="small">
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
        <Card title="紀錄" size="small">
          <HistoryPanel history={detail.status_history} forwards={detail.forwards} />
        </Card>
      </Space>
    </>
  );
}
