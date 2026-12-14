// 收件趨勢的日期與分桶工具（純函式，不呼叫 API）。
// 所有日期為台北時間的 YYYY-MM-DD（含起迄）。短區間按週、長區間按月，時間軸連續。
import type { DateRange } from './types';

export type TrendPreset = 'weeks4' | 'half' | 'year' | 'custom';
export type CompareMode = 'off' | 'lastYear' | 'custom';
export type Granularity = 'week' | 'month';

export interface Bucket {
  start: string;
  end: string;
  count: number | null; // null = 沒有資料（留空）
  current: boolean; // 尚未結束（含今天）
}

const DAY_MS = 86_400_000;
/** 示意資料的起始日：此日之前沒有資料，曲線留空 */
export const MOCK_DATA_START = '2025-06-01';

const toUtc = (iso: string): number => {
  const [y, m, d] = iso.split('-').map(Number);
  return Date.UTC(y, m - 1, d);
};
const fromUtc = (ms: number): string => new Date(ms).toISOString().slice(0, 10);

export function addDays(iso: string, n: number): string {
  return fromUtc(toUtc(iso) + n * DAY_MS);
}

function addMonths(iso: string, n: number): string {
  const [y, m, d] = iso.split('-').map(Number);
  return fromUtc(Date.UTC(y, m - 1 + n, d));
}

function monthStart(iso: string): string {
  return iso.slice(0, 8) + '01';
}

function monthEnd(iso: string): string {
  return addDays(addMonths(monthStart(iso), 1), -1);
}

export function spanDays(range: DateRange): number {
  return Math.round((toUtc(range.end) - toUtc(range.start)) / DAY_MS) + 1;
}

/** 依期間選項算出範圍與粒度。近四週為週一起算的四個完整週（含本週）。 */
export function rangeForPreset(preset: TrendPreset, today: string, custom: DateRange): { range: DateRange; granularity: Granularity } {
  if (preset === 'weeks4') {
    const dow = (new Date(toUtc(today)).getUTCDay() + 6) % 7;
    const monday = addDays(today, -dow);
    return { range: { start: addDays(monday, -21), end: addDays(monday, 6) }, granularity: 'week' };
  }
  if (preset === 'half') {
    return { range: { start: monthStart(addMonths(today, -5)), end: monthEnd(today) }, granularity: 'month' };
  }
  if (preset === 'year') {
    return { range: { start: monthStart(addMonths(today, -11)), end: monthEnd(today) }, granularity: 'month' };
  }
  return { range: custom, granularity: spanDays(custom) <= 92 ? 'week' : 'month' };
}

/** 把範圍切成連續的週或月；最後一段截在迄日。 */
export function makeBuckets(range: DateRange, granularity: Granularity, today: string): Omit<Bucket, 'count'>[] {
  const out: Omit<Bucket, 'count'>[] = [];
  if (granularity === 'week') {
    for (let s = range.start; s <= range.end; s = addDays(s, 7)) {
      const e = addDays(s, 6) > range.end ? range.end : addDays(s, 6);
      out.push({ start: s, end: e, current: s <= today && today <= e });
    }
  } else {
    for (let s = monthStart(range.start); s <= range.end; s = addMonths(s, 1)) {
      const e = monthEnd(s);
      out.push({ start: s, end: e, current: s <= today && today <= e });
    }
  }
  return out;
}

/** 比較期範圍：去年同期（整段往前一年）或自訂起日（以本期等長）。 */
export function compareRangeFor(mode: CompareMode, range: DateRange, customStart: string): DateRange | null {
  if (mode === 'off') return null;
  if (mode === 'lastYear') {
    return { start: addMonths(range.start, -12), end: addMonths(range.end, -12) };
  }
  return { start: customStart, end: addDays(customStart, spanDays(range) - 1) };
}

/** 示意資料：依職缺與期間產生穩定的數字（同一條件每次都一樣）。 */
export function mockCount(bucketStart: string, key: string): number | null {
  if (bucketStart < MOCK_DATA_START) return null;
  let h = 0;
  for (const ch of `${key}|${bucketStart}`) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return h % 9;
}
