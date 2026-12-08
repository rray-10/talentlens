// TalentLens 視覺設定（依品牌交付包的設計 tokens，淺色與深色）。
// 所有顏色與字體集中在這裡：antd 元件讀 buildTheme()，global.css 讀 getCssVariables()；元件內不寫死色碼。
import { theme as antdTheme, type ThemeConfig } from 'antd';
import type { MappingAlgorithm } from 'antd/es/theme/interface';

export type ThemeMode = 'light' | 'dark';

export interface Palette {
  background: string;
  surface: string;
  /** 頁首與側欄底色 */
  chrome: string;
  text: string;
  muted: string;
  placeholder: string;
  border: string;
  /** 版面分隔線 */
  line: string;
  /** 主要操作色與其上的文字色 */
  action: string;
  actionText: string;
  actionHover?: string;
  /** 選取底色 */
  tint: string;
  table: string;
  tableHead: string;
  tableHover: string;
  /** 首頁 KPI 卡片底色、懸停底色、圖示底與圖示字色 */
  kpi: string;
  kpiHover: string;
  kpiIcon: string;
  kpiIconText: string;
  /** 趨勢圖面板底色、格線、主線色、本週標示色 */
  chartPanel: string;
  chartGrid: string;
  chartLine: string;
  chartCurrent: string;
  /** 錯誤色（異常數字與圖示） */
  error: string;
  /** 表格隔行底色（降低對比） */
  tableStripe: string;
  /** 多職缺比較時的線條顏色（依序使用） */
  chartSeries: string[];
}

const LIGHT: Palette = {
  background: '#F8FAFC',
  surface: '#FFFFFF',
  chrome: '#FFFFFF',
  text: '#0F172A',
  muted: '#475569',
  placeholder: '#94A3B8',
  border: '#CBD5E1',
  line: '#E2E8F0',
  action: '#0F3B8C',
  actionText: '#FFFFFF',
  tint: '#ECEFF6',
  table: '#FFFFFF',
  tableHead: '#ECEFF6',
  tableHover: '#F1F5F9',
  kpi: '#FFFFFF',
  kpiHover: '#ECEFF6',
  kpiIcon: '#ECEFF6',
  kpiIconText: '#0F3B8C',
  chartPanel: '#FFFFFF',
  chartGrid: '#E2E8F0',
  chartLine: '#0F3B8C',
  chartCurrent: '#0F3B8C',
  error: '#DC2626',
  tableStripe: '#F8FAFC',
  chartSeries: ['#0F3B8C', '#0E7C6B', '#7C3AED', '#B45309', '#BE185D', '#475569'],
};

/** 深色：石板灰（登入頁與登入後各頁一致） */
const DARK: Palette = {
  background: '#1A2536',
  surface: '#2E3E54',
  chrome: '#202D40',
  text: '#EDF1F8',
  muted: '#BBC8DB',
  placeholder: '#A9B8CF',
  border: '#65768E',
  line: '#5B6D86',
  action: '#B8CEFE',
  actionHover: '#D3E0FE',
  actionText: '#152235',
  tint: '#415874',
  table: '#26354A',
  tableHead: '#455C77',
  tableHover: '#455E7B',
  kpi: '#25354B',
  kpiHover: '#30445F',
  kpiIcon: '#CADFFF',
  kpiIconText: '#20395D',
  chartPanel: '#35465D',
  chartGrid: 'rgb(218 231 251 / 19%)',
  chartLine: '#CADFFF',
  chartCurrent: '#B8CEFE',
  error: '#FFB4AB',
  tableStripe: '#2B3A50',
  chartSeries: ['#CADFFF', '#9EE6D5', '#D8B4FE', '#F6DF9B', '#F9A8D4', '#BBC8DB'],
};

export const PALETTES = { light: LIGHT, dark: DARK } as const;

/** 品牌固定色：不隨深淺模式改變（登入頁左側品牌區） */
const BRAND_PANEL = { background: '#0F3B8C', text: '#FFFFFF' } as const;

const SEMANTIC = {
  success: '#16A34A',
  warning: '#D97706',
  error: '#DC2626',
  info: '#2563EB',
} as const;

export const FONT_FAMILY =
  "'Manrope Variable', 'Noto Sans TC Variable', 'Microsoft JhengHei', 'PingFang TC', system-ui, sans-serif";

export const LAYOUT = {
  headerHeight: 72,
  siderWidth: 216,
  siderCollapsedWidth: 72,
} as const;

/** 提供給 global.css 的變數 */
export function getCssVariables(palette: Palette): Record<string, string> {
  return {
    '--tl-action': palette.action,
    '--tl-text': palette.text,
    '--tl-muted': palette.muted,
    '--tl-background': palette.background,
    '--tl-surface': palette.surface,
    '--tl-line': palette.line,
    '--tl-tint': palette.tint,
    '--tl-brand-bg': BRAND_PANEL.background,
    '--tl-brand-text': BRAND_PANEL.text,
    '--tl-font': FONT_FAMILY,
    '--tl-kpi': palette.kpi,
    '--tl-kpi-hover': palette.kpiHover,
    '--tl-kpi-icon': palette.kpiIcon,
    '--tl-kpi-icon-text': palette.kpiIconText,
    '--tl-chart-panel': palette.chartPanel,
    '--tl-chart-grid': palette.chartGrid,
    '--tl-chart-line': palette.chartLine,
    '--tl-chart-current': palette.chartCurrent,
    '--tl-error': palette.error,
    '--tl-table-stripe': palette.tableStripe,
    ...Object.fromEntries(palette.chartSeries.map((c, i) => [`--tl-series-${i}`, c])),
  };
}

/**
 * antd 的深色演算法會自行調暗主色；這裡在演算結果上蓋回交付包指定的色碼。
 * （主色屬於 seed token，只寫在 token 內會被演算法改掉）
 */
function darkWithExactAction(palette: Palette): MappingAlgorithm {
  return (seed, map) => ({
    ...antdTheme.darkAlgorithm(seed, map),
    colorPrimary: palette.action,
    colorPrimaryHover: palette.actionHover ?? palette.action,
    colorPrimaryActive: palette.action,
    colorLink: palette.action,
    colorLinkHover: palette.actionHover ?? palette.action,
  });
}

export function buildTheme(mode: ThemeMode, palette: Palette): ThemeConfig {
  return {
    algorithm: mode === 'dark' ? darkWithExactAction(palette) : antdTheme.defaultAlgorithm,
    token: {
      colorPrimary: palette.action,
      colorLink: palette.action,
      colorInfo: SEMANTIC.info,
      colorSuccess: SEMANTIC.success,
      colorWarning: SEMANTIC.warning,
      colorError: SEMANTIC.error,
      colorText: palette.text,
      colorTextSecondary: palette.muted,
      colorTextPlaceholder: palette.placeholder,
      colorBgLayout: palette.background,
      colorBgContainer: palette.surface,
      colorBgElevated: palette.surface,
      colorBorder: palette.border,
      colorBorderSecondary: palette.line,
      fontFamily: FONT_FAMILY,
      fontSize: 14,
      fontSizeHeading1: 32,
      fontSizeHeading2: 24,
      fontSizeHeading3: 20,
      fontSizeHeading4: 16,
      fontWeightStrong: 700,
      borderRadius: 8,
      borderRadiusLG: 12,
      controlHeight: 40,
    },
    components: {
      Layout: {
        headerBg: palette.chrome,
        headerHeight: LAYOUT.headerHeight,
        headerPadding: '0 24px',
        siderBg: palette.chrome,
        bodyBg: palette.background,
      },
      Menu: {
        itemBg: palette.chrome,
        itemColor: palette.muted,
        itemSelectedBg: palette.tint,
        itemSelectedColor: mode === 'dark' ? palette.text : palette.action,
        itemHeight: 44,
        itemBorderRadius: 8,
        itemMarginInline: 14,
        itemMarginBlock: 4,
        iconSize: 18,
      },
      Button: {
        fontWeight: 600,
        primaryColor: palette.actionText,
      },
      Table: {
        colorBgContainer: palette.table,
        headerBg: palette.tableHead,
        rowHoverBg: palette.tableHover,
        cellPaddingBlock: 13,
      },
      Card: {
        paddingLG: 20,
      },
    },
  };
}
