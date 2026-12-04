// 角色型別與中文名稱對照

export const ROLES = ['admin', 'recruiter', 'manager'] as const;

export type Role = (typeof ROLES)[number];

export const ROLE_LABELS: Record<Role, string> = {
  admin: '系統管理員',
  recruiter: '招募專員',
  manager: '用人主管',
};
