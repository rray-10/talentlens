// 權限管理分頁：「帳號」「職缺與負責人」。表單有未儲存內容時切換分頁，先確認是否放棄。
import { useState } from 'react';
import { Tabs } from 'antd';
import { useLocation, useNavigate } from 'react-router-dom';
import { getRoute } from '../../app/routeConfig';
import { ConfirmDialog } from '../../components/ConfirmDialog';

export interface AdminTabsProps {
  /** 目前頁面的表單是否有未儲存的修改 */
  dirty?: boolean;
}

export function AdminTabs({ dirty = false }: AdminTabsProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const [pendingPath, setPendingPath] = useState<string | null>(null);

  const accountsPath = getRoute('adminAccounts').path;
  const jobsPath = getRoute('adminJobs').path;
  const teamsPath = getRoute('adminTeams').path;
  const activeKey = location.pathname.startsWith(jobsPath)
    ? jobsPath
    : location.pathname.startsWith(teamsPath)
      ? teamsPath
      : accountsPath;

  const handleChange = (key: string) => {
    if (key === activeKey) {
      return;
    }
    if (dirty) {
      setPendingPath(key);
      return;
    }
    navigate(key);
  };

  return (
    <>
      <Tabs
        activeKey={activeKey}
        onChange={handleChange}
        items={[
          { key: accountsPath, label: '帳號' },
          { key: jobsPath, label: '職缺與負責人' },
          { key: teamsPath, label: '組別' },
        ]}
      />
      <ConfirmDialog
        open={pendingPath !== null}
        title="放棄未儲存的修改？"
        content="切換分頁後，目前表單中尚未儲存的內容會遺失。"
        confirmText="放棄修改"
        danger
        onConfirm={() => {
          const target = pendingPath;
          setPendingPath(null);
          if (target !== null) {
            navigate(target);
          }
        }}
        onCancel={() => setPendingPath(null)}
      />
    </>
  );
}
