// 週報日期工具。所有日期以台北時間計算，與後端規則一致（最長一年、迄日不得早於起日）。
import type { Period } from './types';

const TAIPEI_TIME_ZONE = 'Asia/Taipei';
const MAX_PERIOD_DAYS = 366;
const DAY_MS = 86_400_000;

const dayFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: TAIPEI_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

/** 台北時間的今天，格式 YYYY-MM-DD */
export function taipeiToday(now: Date = new Date()): string {
  return dayFormatter.format(now);
}

function toUtc(iso: string): number {
  const [y, m, d] = iso.split('-').map(Number);
  return Date.UTC(y, m - 1, d);
}

function fromUtc(ms: number): string {
  return new Date(ms).toISOString().slice(0, 10);
}

/** 包含 today 的那一週的週一 */
export function thisMonday(today: string): string {
  const t = toUtc(today);
  // 週一為 1；JS 的 getUTCDay 週日為 0
  const weekday = (new Date(t).getUTCDay() + 6) % 7;
  return fromUtc(t - weekday * DAY_MS);
}

/** 上一個完整週（週一至週日）；今天是週一時，上週為前一個週一至週日。 */
export function lastWeekPeriod(today: string): Period {
  const monday = toUtc(thisMonday(today));
  return { start: fromUtc(monday - 7 * DAY_MS), end: fromUtc(monday - DAY_MS) };
}

/** 回傳錯誤訊息；合法時回傳 null */
export function validatePeriod(period: Period): string | null {
  if (!period.start || !period.end) {
    return '請選擇起日與迄日。';
  }
  const days = (toUtc(period.end) - toUtc(period.start)) / DAY_MS + 1;
  if (days < 1) {
    return '迄日不可早於起日。';
  }
  if (days > MAX_PERIOD_DAYS) {
    return '日期區間最長一年。';
  }
  return null;
}

/** 比率顯示：null 顯示「—」，否則顯示百分比（一位小數） */
export function formatRate(rate: number | null): string {
  return rate === null ? '—' : `${(rate * 100).toFixed(1)}%`;
}
