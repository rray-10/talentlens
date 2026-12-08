// 轉寄的資料來源。
// 第一階段：假資料，回應格式與後端 POST /resumes/{id}/forwards 相同。
// 接後端時只改這個檔案內部的實作；彈窗與頁面不需修改。
import type { ForwardDraft, ManagerOption } from './ForwardModal';

export interface ResumeSummary {
  id: number;
  applicantName: string;
  jobTitle: string;
  status: string;
  attachmentName: string | null;
}

export interface RecipientResult {
  recipient_id: number;
  email: string;
  ok: boolean;
  error: string | null;
}

export interface ForwardResponse {
  batch_id: string;
  results: RecipientResult[];
  status_changed: boolean;
}

const delay = <T,>(value: T): Promise<T> => new Promise((resolve) => setTimeout(() => resolve(value), 300));

const MOCK_MANAGERS: ManagerOption[] = [
  { id: 4, name: '黃思齊', department: '研發部' },
  { id: 5, name: '吳欣怡', department: '設計部' },
  { id: 6, name: '李承翰', department: '研發部' },
];

const MOCK_RESUMES: Record<number, ResumeSummary> = {
  1: { id: 1, applicantName: '許宜珊', jobTitle: 'Java 後端工程師', status: '待篩選', attachmentName: '許宜珊_履歷.pdf' },
  2: { id: 2, applicantName: '張子維', jobTitle: '前端工程師', status: '已轉寄主管', attachmentName: null },
};

export function getManagers(): Promise<ManagerOption[]> {
  return delay(MOCK_MANAGERS);
}

export function getResumeSummary(resumeId: number): Promise<ResumeSummary> {
  const found = MOCK_RESUMES[resumeId];
  if (!found) {
    return Promise.reject(new Error('找不到此履歷'));
  }
  return delay(found);
}

export function submitForward(resumeId: number, draft: ForwardDraft): Promise<ForwardResponse> {
  const resume = MOCK_RESUMES[resumeId];
  const results: RecipientResult[] = draft.recipientIds.map((id) => {
    const manager = MOCK_MANAGERS.find((m) => m.id === id);
    return {
      recipient_id: id,
      email: manager ? `manager${id}@example.test` : `unknown${id}@example.test`,
      ok: true,
      error: null,
    };
  });
  return delay({
    batch_id: `mock-${resumeId}-${Date.now()}`,
    results,
    status_changed: resume?.status === '待篩選',
  });
}
