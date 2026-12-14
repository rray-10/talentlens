// 履歷來源的固定順序與配色：同一來源在不同篩選下顏色不變。「其他（待確認）」使用中性色。
export const SOURCE_ORDER = ['104', '111', '小雞上工', '內推', '自行投遞', '其他（待確認）'] as const;

export function sourceColor(source: string): string {
  const index = SOURCE_ORDER.indexOf(source as (typeof SOURCE_ORDER)[number]);
  if (index < 0 || source === '其他（待確認）') return 'var(--tl-muted)';
  return `var(--tl-series-${index})`;
}

/** 依固定順序排序；不在清單內的來源排在最後 */
export function sortSources<T extends { source: string }>(rows: T[]): T[] {
  const rank = (s: string) => {
    const i = SOURCE_ORDER.indexOf(s as (typeof SOURCE_ORDER)[number]);
    return i < 0 ? SOURCE_ORDER.length : i;
  };
  return [...rows].sort((a, b) => rank(a.source) - rank(b.source));
}
