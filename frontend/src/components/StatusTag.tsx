// 履歷狀態標籤
import { Tag } from 'antd';
import { RESUME_STATUS_COLOR, type ResumeStatus } from '../lib/constants';

export interface StatusTagProps {
  status: ResumeStatus;
}

export function StatusTag({ status }: StatusTagProps) {
  return <Tag color={RESUME_STATUS_COLOR[status]}>{status}</Tag>;
}
