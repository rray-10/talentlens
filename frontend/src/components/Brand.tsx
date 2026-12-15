// 品牌標誌（TalentLens 官方組合標誌）。素材取自品牌交付包，不可拉伸、重打字樣或改色。
import lockupDark from '../assets/brand/talentlens-lockup-dark.svg';
import lockupLight from '../assets/brand/talentlens-lockup-light.svg';

export interface BrandProps {
  /** 標誌所在的底色：淺色底用 light，深色底用 dark */
  background?: 'light' | 'dark';
  /** 顯示寬度（px）；高度依原始比例自動計算 */
  width?: number;
}

export function Brand({ background = 'light', width = 153 }: BrandProps) {
  return (
    <img
      src={background === 'dark' ? lockupDark : lockupLight}
      alt="TalentLens"
      width={width}
      style={{ display: 'block', height: 'auto' }}
    />
  );
}
