// P03 履歷列表的表格：勾選欄、8 個資料欄、未讀粗體、姓名後的標籤；每格都是真正的連結（可 Ctrl／中鍵另開分頁）
//
// 暫時直接使用 antd Table：共用的 components/DataTable 目前不支援勾選欄。
// 之後 DataTable 加上 rowSelection 時，可改回 DataTable（排序與分頁的串接邏輯與它相同）。
import type { ReactNode } from 'react';
import { Space, Table, Tag, Typography, type TableColumnsType, type TableProps } from 'antd';
import { Link } from 'react-router-dom';
import { RESUME_SORT_FIELDS, type ResumeListItem, type ResumeSortField } from '../../api/resumes';
import type { DataTablePagination, SortDirection } from '../../components/DataTable';
import { StatusTag } from '../../components/StatusTag';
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
  statusTitle?: string;
}

function Unparsed() {
  return <Typography.Text type="secondary">{UNPARSED_TEXT}</Typography.Text>;
}

function orUnparsed(value: string | null): ReactNode {
  return value === null || value === '' ? <Unparsed /> : value;
}

function educationText(item: ResumeListItem): ReactNode {
  const text = [item.school, item.major, item.degree].filter((v) => v !== null && v !== '').join(' ');
  return text === '' ? <Unparsed /> : text;
}

function NameCell({ item }: { item: ResumeListItem }) {
  return (
    <Space size={4}>
      {orUnparsed(item.name)}
      {item.duplicate_of !== null ? <Tag color="orange">重複投遞</Tag> : null}
      {item.parse_failed ? <Tag color="red">解析失敗</Tag> : null}
      {item.needs_manual_fill ? <Tag color="gold">待人工補填</Tag> : null}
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
  statusTitle = '狀態',
}: ResumeTableProps) {
  // 整列可點：每一格都包成同一個連結，未讀時整列粗體
  const cell =
    (render: (item: ResumeListItem) => ReactNode) =>
    (_value: unknown, item: ResumeListItem) => (
      <Link
        to={`/resumes/${item.id}${search}`}
        style={{
          display: 'block',
          color: 'inherit',
          whiteSpace: 'nowrap',
          fontWeight: item.is_read ? undefined : 600,
        }}
      >
        {render(item)}
      </Link>
    );

  const sortable = { sorter: true, sortDirections: SORT_DIRECTIONS } as const;

  const columns: TableColumnsType<ResumeListItem> = [
    {
      key: 'received_at',
      title: '收信時間',
      width: 150,
      ...sortable,
      render: cell((item) => formatDateTime(item.received_at)),
    },
    { key: 'name', title: '姓名', ...sortable, render: cell((item) => <NameCell item={item} />) },
    { key: 'job', title: '應徵職缺', width: 170, ...sortable, render: cell((item) => item.job_title) },
    { key: 'source', title: '來源管道', width: 120, ...sortable, render: cell((item) => orUnparsed(item.source)) },
    { key: 'education', title: '最高學歷', width: 280, ...sortable, render: cell(educationText) },
    {
      key: 'experience',
      title: '年資',
      width: 100,
      ...sortable,
      render: cell((item) => orUnparsed(item.experience_range)),
    },
    {
      key: 'status',
      title: statusTitle,
      width: 110,
      ...sortable,
      render: cell((item) => <StatusTag status={item.status} />),
    },
    {
      key: 'recruiter',
      title: '負責 HR',
      width: 100,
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
