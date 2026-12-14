// 設定 → 歷史紀錄（僅系統管理員）：匯入人資系統匯出的 Excel，供歷史比對使用。
import { PageHeader } from '../../../components/PageHeader';
import { AdminTabs } from '../../../features/admin/AdminTabs';
import { HistoryImport } from '../../../features/admin/history/HistoryImport';

export function AdminHistoryPage() {
  return (
    <>
      <PageHeader title="歷史紀錄" />
      <AdminTabs />
      <HistoryImport />
    </>
  );
}
