// P04 履歷詳情：進頁呼叫詳情 API（後端同時檢查權限並標為已讀）；無權 403 → P09，不存在 404 → P10。
// 網址上的 query string 沿用列表的條件：返回列表、上一份／下一份都用它。
import { useEffect, useState } from 'react';
import { Alert, Button, Card, Space, Typography, message } from 'antd';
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
import { HistoryCheckCard } from '../../features/resumes/HistoryCheckCard';
import { HistoryPanel } from '../../features/resumes/HistoryPanel';
import { MatchResultsCard } from '../../features/resumes/MatchResultsCard';
import { NotesPanel } from '../../features/resumes/NotesPanel';
import { ParsedFields } from '../../features/resumes/ParsedFields';
import { ReferralCard } from '../../features/resumes/ReferralCard';
import { ResumeEditForm } from '../../features/resumes/ResumeEditForm';
import { ImportConflictAlert } from '../../features/resumes/ImportConflictAlert';
import { ResumeSummary } from '../../features/resumes/ResumeSummary';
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

  // 切換到另一份履歷（上一份、下一份、轉介成立後）時，從頁面最上方開始
  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [id]);
  const queryClient = useQueryClient();
  const [messageApi, messageHolder] = message.useMessage();
  const [editing, setEditing] = useState(false);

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
  // 轉介區塊只在要轉介的履歷（不符合）或已有轉介紀錄時呈現
  const showReferral = canReferralCandidate || detail.referrals.length > 0;

  // 已結案：整頁底色稍微灰階，一眼就能看出是結案、不會再動的履歷（卡片維持白色）
  return (
    <div
      className={detail.closed ? 'resume-closed' : undefined}
      style={detail.closed ? { background: '#e6e8ec', margin: -24, padding: 24, minHeight: '100%' } : undefined}
    >
      {/* 已結案：卡片也改成淺灰，整個內容區像蓋上一層灰色（側欄與頂列維持原樣） */}
      {detail.closed ? <style>{'.resume-closed .ant-card { background: #f5f6f8; }'}</style> : null}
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
      {/* 待人工補填依實際內容判斷（缺哪些欄位就列出來），不看來源 */}
      {detail.resume.parse_failed || detail.missing_fields.length > 0 ? (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message={detail.resume.parse_failed ? '解析失敗' : '待人工補填'}
          description={
            detail.resume.parse_failed
              ? `信件無法完整解析，請依原始信件補上。${
                  detail.missing_fields.length > 0 ? `必要欄位未解析：${detail.missing_fields.join('、')}` : ''
                }`
              : `以下欄位未解析，請依履歷內容補上：${detail.missing_fields.join('、')}`
          }
        />
      ) : null}

      {/* 上方：媒合結果與履歷內容（全寬） */}
      <Card title="媒合結果" size="small" style={{ marginBottom: 16 }}>
        <MatchResultsCard
          resumeId={id}
          results={detail.match_results}
          reminders={detail.reminders}
          canReview={detail.can_edit && !detail.closed}
          onDone={(text) => {
            void messageApi.success(text);
            reload();
          }}
          onError={(text) => void messageApi.error(text)}
        />
      </Card>
      {detail.import_conflicts.length > 0 ? (
        <ImportConflictAlert resumeId={id} conflicts={detail.import_conflicts} />
      ) : null}
      <Card
        title="履歷內容"
        size="small"
        style={{ marginBottom: 16 }}
        extra={
          detail.can_edit_fields && !editing ? (
            <Button size="small" onClick={() => setEditing(true)}>
              編輯
            </Button>
          ) : null
        }
      >
        {editing ? (
          <ResumeEditForm
            detail={detail}
            onDone={() => {
              setEditing(false);
              reload();
            }}
            onCancel={() => setEditing(false)}
          />
        ) : (
          <ParsedFields detail={detail} />
        )}
      </Card>

      {/* 下方：左右各半。左：投遞紀錄與來源信件；右：流程、轉介（需要時）、紀錄、備註 */}
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)', gap: 16, alignItems: 'start' }}>
        {/* 左：投遞紀錄、歷史紀錄、備註 */}
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Card title="投遞紀錄" size="small">
            <DeliveriesCard
              resumeId={id}
              deliveries={detail.deliveries}
              emails={detail.emails}
              attachments={detail.attachments}
              onRead={() => emailsReadMutation.mutate()}
            />
          </Card>
          <Card title="歷史比對" size="small">
            <HistoryCheckCard check={detail.history_check} />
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
        {/* 右：流程、轉介、操作紀錄 */}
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
          {showReferral ? (
            <Card title="轉介" size="small">
              <ReferralCard
                resumeId={id}
                referrals={detail.referrals}
                canEdit={detail.can_edit}
                onDone={(text) => {
                  void messageApi.success(text);
                  reload();
                }}
                onError={(text) => void messageApi.error(text)}
              />
            </Card>
          ) : null}
          <Card title="操作紀錄" size="small">
            <HistoryPanel history={detail.status_history} />
          </Card>
        </Space>
      </div>
    </div>
  );
}
