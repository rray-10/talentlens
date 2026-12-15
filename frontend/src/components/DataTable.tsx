// Ant Design Table 包裝：伺服器端分頁與排序（頁碼與排序狀態由呼叫端管理，通常來自 useQueryState）
import { Table, type TableColumnsType, type TableProps } from 'antd';

export type SortDirection = 'asc' | 'desc';

export interface DataTablePagination {
  total: number;
  page: number;
  pageSize: number;
  onChange: (page: number, pageSize: number) => void;
}

export interface DataTableSort {
  /** 目前排序的欄位（對應欄位的 key） */
  field: string;
  order: SortDirection | null;
  /** 排序欄位標記為 sorter 的欄位，點擊表頭時呼叫；order 為 null 代表取消排序 */
  onChange: (field: string, order: SortDirection | null) => void;
}

export interface DataTableProps<T extends object> {
  /** 可排序欄位需設定 key（即排序欄位名）與 sorter: true */
  columns: TableColumnsType<T>;
  dataSource: T[];
  loading?: boolean;
  rowKey: string | ((record: T) => string);
  pagination: DataTablePagination;
  sort?: DataTableSort;
  onRowClick?: (record: T) => void;
}

function toAntdOrder(order: SortDirection | null): 'ascend' | 'descend' | null {
  if (order === 'asc') {
    return 'ascend';
  }
  if (order === 'desc') {
    return 'descend';
  }
  return null;
}

export function DataTable<T extends object>({
  columns,
  dataSource,
  loading = false,
  rowKey,
  pagination,
  sort,
  onRowClick,
}: DataTableProps<T>) {
  // 由 sort prop 控制表頭的排序圖示，不由 antd 內部自行排序
  const controlledColumns: TableColumnsType<T> =
    sort === undefined
      ? columns
      : columns.map((column) => {
          if (column.key === undefined || !column.sorter) {
            return column;
          }
          return {
            ...column,
            sortOrder: column.key === sort.field ? toAntdOrder(sort.order) : null,
          };
        });

  const handleChange: NonNullable<TableProps<T>['onChange']> = (
    paginationConfig,
    _filters,
    sorter,
    extra,
  ) => {
    if (extra.action === 'paginate') {
      pagination.onChange(
        paginationConfig.current ?? pagination.page,
        paginationConfig.pageSize ?? pagination.pageSize,
      );
      return;
    }
    if (extra.action === 'sort' && sort !== undefined) {
      const current = Array.isArray(sorter) ? sorter[0] : sorter;
      const field = current?.columnKey !== undefined ? String(current.columnKey) : sort.field;
      const order: SortDirection | null =
        current?.order === 'ascend' ? 'asc' : current?.order === 'descend' ? 'desc' : null;
      sort.onChange(field, order);
    }
  };

  return (
    <Table<T>
      columns={controlledColumns}
      dataSource={dataSource}
      loading={loading}
      rowKey={rowKey}
      onChange={handleChange}
      // 欄位多時在表格內水平捲動，不讓整個頁面捲動
      scroll={{ x: 'max-content' }}
      pagination={{
        current: pagination.page,
        pageSize: pagination.pageSize,
        total: pagination.total,
        showSizeChanger: false,
        showTotal: (total) => `共 ${total} 筆`,
      }}
      onRow={
        onRowClick === undefined
          ? undefined
          : (record) => ({
              onClick: () => onRowClick(record),
              style: { cursor: 'pointer' },
            })
      }
    />
  );
}
