// P04 歷史比對：依 Email 或手機同一人，列出應徵、面試、任職紀錄與黑名單（是／否）。
// 沒有任何紀錄時只顯示一句「沒有歷史紀錄」。黑名單只顯示是否，不顯示原因。
import { Space, Typography } from 'antd';
import type { HistoryCheck, HistoryCheckEntry } from '../../api/resumes';

function formatDate(value: string | null): string {
  return value === null ? '—' : value.replace(/-/g, '/');
}

function entryText(entry: HistoryCheckEntry): string {
  return [formatDate(entry.date), entry.job_title, entry.outcome].filter((v) => v !== null && v !== '—').join('，');
}

function Row({ label, items }: { label: string; items: HistoryCheckEntry[] }) {
  return (
    <div style={{ display: 'flex', gap: 12, padding: '6px 0', borderBottom: '1px solid #f0f1f3' }}>
      <Typography.Text type="secondary" style={{ width: 72, flex: 'none' }}>{label}</Typography.Text>
      {items.length === 0 ? (
        <Typography.Text>無</Typography.Text>
      ) : (
        <Space direction="vertical" size={2}>
          {items.map((entry, index) => (
            <Typography.Text key={index}>
              {entryText(entry)}
              {entry.ended_on ? `（至 ${formatDate(entry.ended_on)}）` : ''}
            </Typography.Text>
          ))}
        </Space>
      )}
    </div>
  );
}

export function HistoryCheckCard({ check }: { check: HistoryCheck }) {
  // 只要有任何一筆紀錄，應徵、面試、任職三類都完整呈現（沒有的寫「無」）；黑名單一律呈現
  const hasRecords = check.applications.length > 0 || check.interviews.length > 0 || check.employment.length > 0;
  return (
    <>
      {hasRecords ? (
        <>
          <Row label="應徵紀錄" items={check.applications} />
          <Row label="面試紀錄" items={check.interviews} />
          <Row label="任職紀錄" items={check.employment} />
        </>
      ) : (
        <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 6 }}>沒有歷史紀錄</Typography.Text>
      )}
      <div style={{ display: 'flex', gap: 12, padding: '6px 0' }}>
        <Typography.Text type="secondary" style={{ width: 72, flex: 'none' }}>黑名單</Typography.Text>
        <Typography.Text>{check.blacklist_hit ? '是' : '否'}</Typography.Text>
      </div>
    </>
  );
}
