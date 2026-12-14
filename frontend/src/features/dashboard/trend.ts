// 收件趨勢的日期範圍工具（純函式，不呼叫 API）。分桶由後端計算。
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

/** 比較期範圍：去年同期（整段往前一年）或自訂起日（以本期等長）。 */
export function compareRangeFor(mode: CompareMode, range: DateRange, customStart: string): DateRange | null {
  if (mode === 'off') return null;
  if (mode === 'lastYear') {
    return { start: addMonths(range.start, -12), end: addMonths(range.end, -12) };
  }
  return { start: customStart, end: addDays(customStart, spanDays(range) - 1) };
}

