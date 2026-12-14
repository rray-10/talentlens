// 首頁即時卡片：左 Icon、中標題與數字、右 Chevron；整張可點擊，點擊後帶篩選條件前往履歷列表。
// 解析失敗大於 0 時以錯誤色強調；0 時顯示中性色。統計不受週報日期影響。
import { Col, Row } from 'antd';
import { ChevronRight, FileWarning, Inbox, ListFilter, Send, type LucideIcon } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import type { DashboardCards } from './types';

interface CardItem {
  key: string;
  label: string;
  value: number;
  query: string;
  icon: LucideIcon;
  alert?: boolean;
}

export function StatCards({ cards, today }: { cards: DashboardCards; today: string }) {
  const navigate = useNavigate();
  const items: CardItem[] = [
    { key: 'pending', label: '待確認', value: cards.pending, query: 'match_result=待確認', icon: ListFilter },
    { key: 'today', label: '今日新進', value: cards.today_new, query: `received_from=${today}&received_to=${today}`, icon: Inbox },
    { key: 'parse', label: '解析失敗', value: cards.parse_failed, query: 'parse_failed=true', icon: FileWarning, alert: cards.parse_failed > 0 },
    { key: 'waiting', label: '待聯繫', value: cards.waiting_result, query: 'match_result=符合&stage=待聯繫', icon: Send },
  ];

  return (
    <Row gutter={[16, 16]}>
      {items.map((item) => {
        const Icon = item.icon;
        return (
          <Col xs={24} sm={12} xl={6} key={item.key}>
            <button
              type="button"
              className={item.alert ? 'tl-kpi tl-kpi--alert' : 'tl-kpi'}
              onClick={() => navigate(`/resumes?${item.query}`)}
              aria-label={`${item.label} ${item.value} 筆，點擊查看`}
            >
              <span className="tl-kpi-icon" aria-hidden="true">
                <Icon size={20} />
              </span>
              <span className="tl-kpi-body">
                <span className="tl-kpi-label">{item.label}</span>
                <span className="tl-kpi-value">{item.value}</span>
              </span>
              <ChevronRight size={20} className="tl-kpi-chevron" aria-hidden="true" />
            </button>
          </Col>
        );
      })}
    </Row>
  );
}
