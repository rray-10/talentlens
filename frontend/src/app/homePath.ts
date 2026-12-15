// 落地頁規則：登入後、無權限頁、找不到頁面的「回到」按鈕都以此為準
import type { Role } from '../auth/roles';

export interface HomeTarget {
  path: string;
  label: string;
}

const HOME_BY_ROLE: Record<Role, HomeTarget> = {
  admin: { path: '/', label: '回到首頁' },
  recruiter: { path: '/', label: '回到首頁' },
  manager: { path: '/resumes', label: '回到履歷列表' },
};

export function getHomeTarget(role: Role): HomeTarget {
  return HOME_BY_ROLE[role];
}
