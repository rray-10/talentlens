// 首頁即時卡片（四張，依序）：今日收到履歷、符合・待聯繫、待處理轉介、履歷資料不完整。
// 件數來自 /api/dashboard/cards（只計未結案，與履歷列表預設一致）。
// 點擊開啟對應的履歷篩選清單；「待處理轉介」清單尚未支援轉介篩選，點擊暫停（示意）。
import { Col, Row, Tooltip } from 'antd';
import { ChevronRight, CircleAlert, FileWarning, GitBranch, Inbox, Send, type LucideIcon } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import type { DashboardCards } from './types';

interface CardItem {
  key: string;
  label: string;
  value: number;
  query: string | null; // null = 清單尚未支援此篩選
  icon: LucideIcon;
  alert?: boolean;
  info?: string;
}

export function StatCards({ cards, today }: { cards: DashboardCards; today: string }) {
  const navigate = useNavigate();
  const items: CardItem[] = [
    { key: 'today', label: '今日收到履歷', value: cards.today_new, query: `received_from=${today}&received_to=${today}`, icon: Inbox },
    { key: 'contact', label: '符合・待聯繫', value: cards.matched_contact, query: 'match_result=符合&stage=待聯繫', icon: Send },
    { key: 'referral', label: '待處理轉介', value: cards.pending_referral, query: null, icon: GitBranch },
    {
      key: 'parse',
      label: '履歷資料不完整',
      value: cards.parse_failed,
      query: 'parse_failed=true',
      icon: FileWarning,
      alert: cards.parse_failed > 0,
      info: '履歷資料不足，尚未進入職缺配對。請確認或補齊資料後，再進行職缺比對。',
    },
  ];

  return (
    <Row gutter={[16, 16]}>
      {items.map((item) => {
        const Icon = item.icon;
        const disabled = item.query === null;
        const button = (
          <button
            type="button"
            className={item.alert ? 'tl-kpi tl-kpi--alert' : 'tl-kpi'}
            disabled={disabled}
            onClick={() => item.query && navigate(`/resumes?${item.query}`)}
            aria-label={`${item.label} ${item.value} 筆${disabled ? '，清單尚未支援此篩選' : '，點擊查看'}`}
            style={disabled ? { cursor: 'not-allowed', opacity: 0.85 } : undefined}
          >
            <span className="tl-kpi-icon" aria-hidden="true">
              <Icon size={20} />
            </span>
            <span className="tl-kpi-body">
              <span className="tl-kpi-label">
                {item.label}
                {item.info && (
                  <Tooltip title={item.info}>
                    <CircleAlert size={14} aria-label={item.info} style={{ marginLeft: 4, verticalAlign: 'middle' }} />
                  </Tooltip>
                )}
              </span>
              <span className="tl-kpi-value">{item.value}</span>
            </span>
            <ChevronRight size={20} className="tl-kpi-chevron" aria-hidden="true" />
          </button>
        );
        return (
          <Col xs={24} sm={12} xl={6} key={item.key}>
            {disabled ? <Tooltip title="示意：履歷清單尚未支援轉介篩選，待接上後可點擊">{button}</Tooltip> : button}
          </Col>
        );
      })}
    </Row>
  );
}
