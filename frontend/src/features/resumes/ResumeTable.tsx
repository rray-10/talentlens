// P03 履歷列表的表格：勾選欄、9 個資料欄、未讀粗體、姓名後的標籤；每格都是真正的連結（可 Ctrl／中鍵另開分頁）
//
// 暫時直接使用 antd Table：共用的 components/DataTable 目前不支援勾選欄。
// 之後 DataTable 加上 rowSelection 時，可改回 DataTable（排序與分頁的串接邏輯與它相同）。
import type { ReactNode } from 'react';
import { Space, Table, Tag, Tooltip, Typography, type TableColumnsType, type TableProps } from 'antd';
import { Link } from 'react-router-dom';
import { RESUME_SORT_FIELDS, type ResumeListItem, type ResumeSortField } from '../../api/resumes';
import type { DataTablePagination, SortDirection } from '../../components/DataTable';
import { matchTag, stageTag } from './ResumeSummary';

/** 從投遞到今天的天數（台北時間，不足一天以 0 計） */
function waitingDays(receivedAt: string): number {
  return Math.max(0, Math.floor((Date.now() - Date.parse(receivedAt)) / 86_400_000));
}
import { EMPTY_TEXT, UNPARSED_TEXT, formatDateTime } from '../../lib/format';

export interface ResumeTableProps {
  items: ResumeListItem[];
  loading: boolean;
  pagination: DataTablePagination;
  sortField: ResumeSortField;
  sortOrder: SortDirection;
  onSortChange: (field: ResumeSortField, order: SortDirection) => void;
  /** 目前的 query string（含 ?），帶到詳情頁供上一份／下一份與返回列表使用 */
  search: string;
  /** 有傳才顯示勾選欄（用人主管不傳）；只支援同一頁內勾選 */
  selection?: {
    selectedIds: number[];
    onChange: (ids: number[]) => void;
  };
  /** P05 額外的欄位（封存時間、原因、操作），接在 8 個資料欄之後 */
  extraColumns?: TableColumnsType<ResumeListItem>;
  /** 狀態欄標題；P05 為「狀態（封存前）」 */
}

function Unparsed() {
  return <Typography.Text type="secondary">{UNPARSED_TEXT}</Typography.Text>;
}

function orUnparsed(value: string | null): ReactNode {
  return value === null || value === '' ? <Unparsed /> : value;
}

// 姓名旁的標籤：解析失敗（與首頁卡片一致）；滑鼠移上去列出缺的必要欄位
function NameCell({ item }: { item: ResumeListItem }) {
  const tip =
    item.missing_fields.length > 0 ? `必要欄位未解析：${item.missing_fields.join('、')}` : '信件標為解析失敗';
  return (
    <Space size={4} wrap>
      {orUnparsed(item.name)}
      {item.parse_failed ? (
        <Tooltip title={tip}>
          <Tag color="red">解析失敗</Tag>
        </Tooltip>
      ) : null}
    </Space>
  );
}

/** 流程狀態欄：已結案顯示紅色「結案」與灰色的結案原因；未結案有流程階段就顯示階段，尚未進入流程顯示「—」 */
function statusCell(item: ResumeListItem) {
  const main =
    item.closed_at !== null ? (
      <>
        <Tag color="red">結案</Tag>
        {item.close_reason !== null ? <Tag>{item.close_reason}</Tag> : null}
      </>
    ) : item.stage === null ? (
      EMPTY_TEXT
    ) : (
      stageTag(item.stage)
    );
  // 經由轉介的履歷在流程狀態欄標示（與流程階段並列）
  return (
    <Space size={4} wrap>
      {main}
      {item.origin === '轉介' ? <Tag color="purple">經由轉介</Tag> : null}
    </Space>
  );
}

// 第一次點表頭降冪、再點升冪，之後在兩者間切換（不會回到「未排序」）
const SORT_DIRECTIONS: ('descend' | 'ascend')[] = ['descend', 'ascend', 'descend'];

function isSortField(value: string): value is ResumeSortField {
  return (RESUME_SORT_FIELDS as readonly string[]).includes(value);
}

export function ResumeTable({
  items,
  loading,
  pagination,
  sortField,
  sortOrder,
  onSortChange,
  search,
  selection,
  extraColumns = [],
}: ResumeTableProps) {
  // 整列可點：每一格都包成同一個連結，未讀時整列粗體
  const cell =
    (render: (item: ResumeListItem) => ReactNode, wrap = false) =>
    (_value: unknown, item: ResumeListItem) => (
      <Link
        to={`/resumes/${item.id}${search}`}
        style={{
          display: 'block',
          color: 'inherit',
          whiteSpace: wrap ? 'normal' : 'nowrap',
          fontWeight: item.is_read ? undefined : 600,
        }}
      >
        {render(item)}
      </Link>
    );

  const sortable = { sorter: true, sortDirections: SORT_DIRECTIONS } as const;

  // 表頭與篩選名稱一致；key 即排序欄位（見後端 repo.SORT_COLUMNS）。寬度加總約 1200px，MacBook Pro 收合選單時不需水平捲動
  const columns: TableColumnsType<ResumeListItem> = [
    {
      key: 'applied',
      title: '投遞日期',
      width: 120,
      ...sortable,
      render: cell((item) => formatDateTime(item.applied_at)),
    },
    { key: 'name', title: '姓名', width: 110, ...sortable, render: cell((item) => <NameCell item={item} />, true) },
    { key: 'job', title: '應徵職缺', width: 150, ...sortable, render: cell((item) => item.job_title, true) },
    {
      key: 'match',
      title: '配對結果',
      width: 130,
      ...sortable,
      render: cell((item) => matchTag(item.match_result, item.referrable)),
    },
    {
      key: 'condition_summary',
      title: '條件摘要',
      width: 200,
      render: cell((item) => (item.condition_summary === '' ? EMPTY_TEXT : item.condition_summary), true),
    },
    { key: 'status', title: '流程狀態', width: 170, ...sortable, render: cell(statusCell) },
    {
      key: 'waiting',
      title: '待處理天數',
      width: 100,
      ...sortable,
      render: cell((item) => (item.closed_at === null ? `${waitingDays(item.applied_at)} 天` : EMPTY_TEXT)),
    },
    { key: 'source', title: '來源管道', width: 100, ...sortable, render: cell((item) => orUnparsed(item.source)) },
    {
      key: 'recruiter',
      title: '負責 HR',
      width: 90,
      ...sortable,
      render: cell((item) => item.recruiter ?? EMPTY_TEXT),
    },
  ];

  // 由 sortField／sortOrder 控制表頭的排序圖示，不讓 antd 自己排序
  const controlledColumns = [...columns, ...extraColumns].map((column) => ({
    ...column,
    sortOrder:
      column.key === sortField ? (sortOrder === 'asc' ? ('ascend' as const) : ('descend' as const)) : null,
  }));

  const handleChange: NonNullable<TableProps<ResumeListItem>['onChange']> = (
    paginationConfig,
    _filters,
    sorter,
    extra,
  ) => {
    if (extra.action === 'paginate') {
      pagination.onChange(paginationConfig.current ?? pagination.page, pagination.pageSize);
      return;
    }
    if (extra.action === 'sort') {
      const current = Array.isArray(sorter) ? sorter[0] : sorter;
      const field = current?.columnKey !== undefined ? String(current.columnKey) : sortField;
      if (isSortField(field)) {
        onSortChange(field, current?.order === 'ascend' ? 'asc' : 'desc');
      }
    }
  };

  return (
    <Table<ResumeListItem>
      columns={controlledColumns}
      dataSource={items}
      loading={loading}
      rowKey="id"
      onChange={handleChange}
      // 欄位內容不換行；總寬超過畫面時表格內水平捲動
      scroll={{ x: 'max-content' }}
      rowSelection={
        selection === undefined
          ? undefined
          : {
              selectedRowKeys: selection.selectedIds,
              onChange: (keys) => selection.onChange(keys.map(Number)),
              columnWidth: 48,
            }
      }
      pagination={{
        current: pagination.page,
        pageSize: pagination.pageSize,
        total: pagination.total,
        showSizeChanger: false,
        showTotal: (total) => `共 ${total} 筆，每頁 ${pagination.pageSize} 筆`,
      }}
    />
  );
}
