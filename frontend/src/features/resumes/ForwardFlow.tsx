// 轉寄流程：第一步選收件人與內文，第二步確認寄出。
// 放在履歷詳情頁（P04）使用；送出後呼叫 onDone，由頁面更新畫面。
import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Typography } from 'antd';
import { ForwardConfirmModal } from './ForwardConfirmModal';
import { defaultSubject, ForwardModal, type ForwardDraft, type ManagerOption } from './ForwardModal';
import { submitForward, type ForwardResponse } from './forwardService';

export interface ForwardFlowProps {
  open: boolean;
  resumeId: number;
  applicantName: string;
  jobTitle: string;
  attachmentName: string | null;
  managers: ManagerOption[];
  onClose: () => void;
  onDone: (response: ForwardResponse) => void;
}

export function ForwardFlow(props: ForwardFlowProps) {
  const { open, resumeId, applicantName, jobTitle, attachmentName, managers, onClose, onDone } = props;
  const [step, setStep] = useState<'compose' | 'confirm'>('compose');
  const [draft, setDraft] = useState<ForwardDraft | null>(null);
  const [submitError, setSubmitError] = useState<string>('');

  const mutation = useMutation({
    mutationFn: (d: ForwardDraft) => submitForward(resumeId, d),
    onSuccess: (response) => {
      setSubmitError('');
      onDone(response);
    },
    onError: (err: Error) => {
      // 失敗時保留輸入，讓使用者可以再試一次
      setSubmitError(err.message || '寄送失敗，請稍後再試。');
    },
  });

  if (!open) {
    return null;
  }

  const initialDraft: ForwardDraft = {
    recipientIds: [],
    subject: defaultSubject(jobTitle, applicantName),
    body: '您好，推薦以下人選供您參考。',
    includeAttachment: attachmentName !== null,
  };

  if (step === 'compose') {
    return (
      <ForwardModal
        open
        applicantName={applicantName}
        managers={managers}
        attachmentName={attachmentName}
        initialDraft={draft ?? initialDraft}
        onCancel={onClose}
        onNext={(next) => {
          setDraft(next);
          setStep('confirm');
        }}
      />
    );
  }

  if (draft === null) {
    return null;
  }

  return (
    <>
      <ForwardConfirmModal
        open
        draft={draft}
        managers={managers}
        attachmentName={attachmentName}
        submitting={mutation.isPending}
        onBack={() => setStep('compose')}
        onCancel={onClose}
        onConfirm={() => mutation.mutate(draft)}
      />
      {submitError && (
        <Typography.Text type="danger" style={{ position: 'fixed', bottom: 24, left: 24 }}>
          {submitError}
        </Typography.Text>
      )}
    </>
  );
}
