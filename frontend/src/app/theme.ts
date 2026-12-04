// TalentLens 視覺設定（依品牌視覺情緒板）：深藍主色、青綠輔色、淺灰底。
// 所有顏色與字體集中在這裡，元件內不寫死色碼。
import type { ThemeConfig } from 'antd';

export const BRAND = {
  /** 主色：專業、信任、穩定 */
  primary: '#0F3B8C',
  primaryDark: '#0B2D6B',
  /** 輔色：智能、聚焦、激活 */
  accent: '#2EC4B6',
  accentSoft: '#E3F7F4',
  ink: '#1E2A3A',
  muted: '#5B6B7F',
  canvas: '#F4F7FB',
  surface: '#FFFFFF',
  border: '#E3E9F2',
} as const;

// 初稿指定「方正無襯線」；網頁無法保證該字型，依序退回系統的繁中無襯線字型
export const FONT_FAMILY =
  "'Microsoft JhengHei', 'PingFang TC', 'Noto Sans TC', system-ui, -apple-system, 'Segoe UI', sans-serif";

export const appTheme: ThemeConfig = {
  token: {
    colorPrimary: BRAND.primary,
    colorInfo: BRAND.primary,
    colorLink: BRAND.primary,
    colorText: BRAND.ink,
    colorTextSecondary: BRAND.muted,
    colorBgLayout: BRAND.canvas,
    colorBorderSecondary: BRAND.border,
    borderRadius: 10,
    fontFamily: FONT_FAMILY,
  },
  components: {
    Layout: {
      headerBg: BRAND.primary,
      headerHeight: 64,
      headerPadding: '0 24px',
      siderBg: BRAND.surface,
      bodyBg: BRAND.canvas,
    },
    Menu: {
      itemSelectedBg: BRAND.accentSoft,
      itemSelectedColor: BRAND.primary,
      itemBorderRadius: 8,
      itemMarginInline: 8,
    },
  },
};
