// P03「立即抓信」：從收件資料夾匯入新信（與每日排程相同流程）。
// 後端在背景抓信，這裡每 2 秒查一次狀態，完成後顯示摘要、沒處理完的信，並重新查詢列表。
// 按鈕旁顯示最近一次抓信的時間（手動或排程）。權限由後端檢查；頁面只對 admin、recruiter 顯示。
import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Button, List, Modal, Space, Typography, message } from 'antd';
import { ApiError } from '../../api/client';
import {
  getFetchStatus,
  startFetchMailbox,
  type FetchMailboxResult,
  type FetchProblem,
  type FetchStatus,
} from '../../api/mailbox';
import { formatTaipeiText } from '../../lib/format';

const STATUS_KEY = ['imports', 'fetch-status'] as const;
const POLL_MS = 2000;

function summaryText(result: FetchMailboxResult): string {
  if (result.total === 0 && result.reparsed === 0) {
    return '沒有新信件';
  }
  const parts = [`新增 ${result.added} 筆`];
  if (result.duplicate_submission > 0) parts.push(`重複投遞 ${result.duplicate_submission} 筆（已建檔並標為重複）`);
  if (result.skipped > 0) parts.push(`已處理過略過 ${result.skipped} 封`);
  if (result.followup > 0) parts.push(`追問 ${result.followup} 封`);
  if (result.not_application > 0) parts.push(`非應徵信 ${result.not_application} 封`);
  if (result.reparsed > 0) parts.push(`補解析 ${result.reparsed} 筆`);
  if (result.kept > 0) parts.push(`${result.kept} 封未能處理，下次再試`);
  if (result.gave_up > 0) parts.push(`${result.gave_up} 封多次處理失敗，已移到 failed 資料夾，請手動處理`);
  return parts.join('，');
}

/** 沒處理完的信：檔名、主旨（純文字顯示，規則 6）、原因 */
function ProblemList({ problems }: { problems: FetchProblem[] }) {
  return (
    <List
      size="small"
      dataSource={problems}
      renderItem={(problem) => (
        <List.Item>
          <List.Item.Meta
            title={<Typography.Text code>{problem.file_name}</Typography.Text>}
            description={
              <>
                {problem.subject !== null ? <div>主旨：{problem.subject}</div> : null}
                <Typography.Text type="secondary">{problem.reason}</Typography.Text>
              </>
            }
          />
        </List.Item>
      )}
    />
  );
}

function showProblems(problems: FetchProblem[]) {
  Modal.warning({
    title: `${problems.length} 封信沒有處理完成`,
    width: 640,
    okText: '知道了',
    content: <ProblemList problems={problems} />,
  });
}

function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    return error.status === 403 ? '你沒有權限執行此操作' : error.message;
  }
  return '抓信失敗，請稍後再試';
}

function lastRunText(status: FetchStatus | undefined): string | null {
  if (status === undefined || status.running || status.finished_at === null) {
    return null;
  }
  const outcome = status.failed ? '，失敗' : '';
  return `上次抓信：${formatTaipeiText(status.finished_at)}（${status.trigger ?? ''}${outcome}）`;
}

export interface FetchMailboxButtonProps {
  /** 抓信完成後呼叫，P03 會重新查詢列表 */
  onDone: () => void;
}

export function FetchMailboxButton({ onDone }: FetchMailboxButtonProps) {
  const queryClient = useQueryClient();
  // 按下按鈕後等待結果；為 true 時，抓信完成要顯示摘要
  const [waiting, setWaiting] = useState(false);
  const status = useQuery({
    queryKey: STATUS_KEY,
    queryFn: getFetchStatus,
    refetchInterval: (query) => (query.state.data?.running === true ? POLL_MS : false),
  });
  const current = status.data;

  useEffect(() => {
    if (!waiting || current === undefined || current.running) {
      return;
    }
    setWaiting(false);
    if (current.failed || current.result === null) {
      message.error('抓信失敗，請稍後再試');
      return;
    }
    const text = summaryText(current.result);
    if (current.result.problems.length > 0) {
      message.warning(text);
      showProblems(current.result.problems);
    } else {
      message.success(text);
    }
    onDone();
  }, [waiting, current, onDone]);

  const run = async () => {
    try {
      const started = await startFetchMailbox();
      queryClient.setQueryData(STATUS_KEY, started); // running=true，開始輪詢
      setWaiting(true);
    } catch (error) {
      if (error instanceof ApiError && error.code === 'FETCH_RUNNING') {
        // 排程或其他人正在抓信：等它完成後一樣顯示結果
        message.info('正在抓信中，完成後會顯示結果');
        setWaiting(true);
        void queryClient.invalidateQueries({ queryKey: STATUS_KEY });
        return;
      }
      message.error(errorText(error));
    }
  };

  const busy = waiting || current?.running === true;
  const lastRun = lastRunText(current);

  return (
    <Space size={8}>
      {lastRun !== null ? <Typography.Text type="secondary">{lastRun}</Typography.Text> : null}
      <Button loading={busy} onClick={() => void run()}>
        {busy ? '抓信中' : '立即抓信'}
      </Button>
    </Space>
  );
}
