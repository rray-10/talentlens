// 品牌標誌（TalentLens）。目前為占位圖形，正式 logo 到手後只需替換此檔的 SVG 內容。
export interface BrandMarkProps {
  size?: number;
  /** 外圈顏色；深色底使用白色，淺色底使用青綠色 */
  ringColor?: string;
}

export function BrandMark({ size = 32, ringColor = '#2EC4B6' }: BrandMarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" aria-hidden="true" focusable="false">
      <circle cx="24" cy="24" r="20" fill="none" stroke={ringColor} strokeWidth="3" />
      <circle cx="24" cy="24" r="10" fill="none" stroke={ringColor} strokeWidth="2" opacity="0.7" />
      <circle cx="24" cy="24" r="4" fill={ringColor} />
    </svg>
  );
}
