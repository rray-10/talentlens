// P04 履歷詳情（前端 D 負責頁面整體；轉寄流程由阿圭接上）
// 目前只顯示基本資料與「轉寄」按鈕，其餘解析欄位、附件預覽、備註等待前端 D 完成。
import { useState } from 'react';
import { useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Button, Card, Space, Typography } from 'antd';
import { PageHeader } from '../../components/PageHeader';
import { ForwardFlow } from '../../features/resumes/ForwardFlow';
import { getManagers, getResumeSummary, type ForwardResponse } from '../../features/resumes/forwardService';

export function ResumeDetailPage() {
  const { id } = useParams();
  const resumeId = Number(id);
  const queryClient = useQueryClient();
  const [forwardOpen, setForwardOpen] = useState(false);
  const [notice, setNotice] = useState('');

  const resumeQuery = useQuery({
    queryKey: ['resume', resumeId],
    queryFn: () => getResumeSummary(resumeId),
    enabled: Number.isInteger(resumeId),
  });
  const managersQuery = useQuery({ queryKey: ['managers'], queryFn: getManagers });

  const resume = resumeQuery.data;

  const handleDone = (response: ForwardResponse) => {
    const okCount = response.results.filter((r) => r.ok).length;
    const failCount = response.results.length - okCount;
    const parts = [`已寄出 ${okCount} 位`];
    if (failCount > 0) parts.push(`${failCount} 位寄送失敗，可在紀錄中重試`);
    if (response.status_changed) parts.push('履歷狀態已更新為「已轉寄主管」');
    setNotice(parts.join('；'));
    setForwardOpen(false);
    void queryClient.invalidateQueries({ queryKey: ['resume', resumeId] });
  };

  return (
    <>
      <PageHeader title="履歷詳情" />
      {resumeQuery.isError && <Typography.Text type="danger">{(resumeQuery.error as Error).message}</Typography.Text>}
      {resume && (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Card
            title={resume.applicantName}
            extra={
              <Button type="primary" onClick={() => setForwardOpen(true)} disabled={!managersQuery.data}>
                轉寄
              </Button>
            }
          >
            <Typography.Paragraph>應徵職缺：{resume.jobTitle}</Typography.Paragraph>
            <Typography.Paragraph>目前狀態：{resume.status}</Typography.Paragraph>
            {notice && <Typography.Text type="success">{notice}</Typography.Text>}
          </Card>

          <ForwardFlow
            open={forwardOpen}
            resumeId={resume.id}
            applicantName={resume.applicantName}
            jobTitle={resume.jobTitle}
            attachmentName={resume.attachmentName}
            managers={managersQuery.data ?? []}
            onClose={() => setForwardOpen(false)}
            onDone={handleDone}
          />
        </Space>
      )}
    </>
  );
}
