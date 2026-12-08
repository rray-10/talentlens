// 首頁四張即時卡片。統計不受週報日期影響；點擊後帶篩選條件前往履歷列表。
// 樣式對應交付包：左上圖示、右上箭頭、大數字、粗體標籤（見 global.css 的 .tl-kpi）。
import { Col, Row } from 'antd';
import { ArrowUpRight, FileWarning, Inbox, ListFilter, Send, type LucideIcon } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import type { DashboardCards } from './types';

interface CardItem {
  key: string;
  label: string;
  value: number;
  query: string;
  icon: LucideIcon;
}

export function StatCards({ cards, today }: { cards: DashboardCards; today: string }) {
  const navigate = useNavigate();
  const items: CardItem[] = [
    { key: 'pending', label: '待篩選', value: cards.pending, query: 'status=待篩選', icon: ListFilter },
    { key: 'today', label: '今日新進', value: cards.today_new, query: `received_from=${today}&received_to=${today}`, icon: Inbox },
    { key: 'parse', label: '解析失敗', value: cards.parse_failed, query: 'parse_failed=1', icon: FileWarning },
    { key: 'waiting', label: '已轉寄主管等待結果', value: cards.waiting_result, query: 'status=已轉寄主管', icon: Send },
  ];

  return (
    <Row gutter={[16, 16]}>
      {items.map((item) => {
        const Icon = item.icon;
        return (
          <Col xs={24} sm={12} xl={6} key={item.key}>
            <button
              type="button"
              className="tl-kpi"
              onClick={() => navigate(`/resumes?${item.query}`)}
              aria-label={`${item.label} ${item.value} 筆，點擊查看`}
            >
              <span className="tl-kpi-icon" aria-hidden="true">
                <Icon size={20} />
              </span>
              <ArrowUpRight size={18} className="tl-kpi-link" aria-hidden="true" />
              <span className="tl-kpi-value">{item.value}</span>
              <span className="tl-kpi-label">{item.label}</span>
            </button>
          </Col>
        );
      })}
    </Row>
  );
}
