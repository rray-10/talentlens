// 首頁四張即時卡片。統計不受週報日期影響；點擊後帶篩選條件前往履歷列表。
import { Card, Col, Row, Statistic } from 'antd';
import { useNavigate } from 'react-router-dom';
import type { DashboardCards } from './types';

interface CardItem {
  key: string;
  label: string;
  value: number;
  query: string;
}

export function StatCards({ cards }: { cards: DashboardCards }) {
  const navigate = useNavigate();
  const items: CardItem[] = [
    { key: 'pending', label: '待篩選', value: cards.pending, query: 'status=待篩選' },
    { key: 'today', label: '今日新進', value: cards.today_new, query: 'received=today' },
    { key: 'parse', label: '解析失敗', value: cards.parse_failed, query: 'parse_failed=1' },
    { key: 'waiting', label: '已轉寄主管等待結果', value: cards.waiting_result, query: 'status=已轉寄主管' },
  ];

  return (
    <Row gutter={[16, 16]}>
      {items.map((item) => (
        <Col xs={24} sm={12} xl={6} key={item.key}>
          <Card hoverable onClick={() => navigate(`/resumes?${item.query}`)}>
            <Statistic title={item.label} value={item.value} />
          </Card>
        </Col>
      ))}
    </Row>
  );
}
