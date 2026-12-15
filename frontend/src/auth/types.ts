// 登入後的使用者（前端內部使用的最小資料）
import type { Role } from './roles';

export interface CurrentUser {
  id: string;
  name: string;
  role: Role;
}
