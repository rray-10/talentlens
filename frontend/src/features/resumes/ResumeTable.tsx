// P03 履歷列表的表格：8 個資料欄、未讀粗體、姓名後的標籤；每格都是真正的連結（可 Ctrl／中鍵另開分頁）
import type { ReactNode } from 'react';
import { Space, Tag, Typography, type TableColumnsType } from 'antd';
import { Link } from 'react-router-dom';
import { RESUME_SORT_FIELDS, type ResumeListItem, type ResumeSortField } from '../../api/resumes';
import { DataTable, type DataTablePagination, type SortDirection } from '../../components/DataTable';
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
    <Space size={4} wrap>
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
}: ResumeTableProps) {
  // 整列可點：每一格都包成同一個連結，未讀時整列粗體
  const cell =
    (render: (item: ResumeListItem) => ReactNode) =>
    (_value: unknown, item: ResumeListItem) => (
      <Link
        to={`/resumes/${item.id}${search}`}
        style={{ display: 'block', color: 'inherit', fontWeight: item.is_read ? undefined : 600 }}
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
    { key: 'job', title: '應徵職缺', ...sortable, render: cell((item) => item.job_title) },
    { key: 'source', title: '來源管道', ...sortable, render: cell((item) => orUnparsed(item.source)) },
    { key: 'education', title: '最高學歷', ...sortable, render: cell(educationText) },
    {
      key: 'experience',
      title: '年資',
      width: 100,
      ...sortable,
      render: cell((item) => orUnparsed(item.experience_range)),
    },
    {
      key: 'status',
      title: '狀態',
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

  return (
    <DataTable<ResumeListItem>
      columns={columns}
      dataSource={items}
      loading={loading}
      rowKey={(item) => String(item.id)}
      pagination={pagination}
      sort={{
        field: sortField,
        order: sortOrder,
        onChange: (field, order) => {
          if (isSortField(field)) {
            onSortChange(field, order ?? 'desc');
          }
        },
      }}
    />
  );
}
