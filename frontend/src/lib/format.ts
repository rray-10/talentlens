// 格式化工具；所有日期一律以台北時間顯示

/** 解析失敗的欄位（例如履歷欄位無法辨識） */
export const UNPARSED_TEXT = '未解析';

/** 系統值為空時顯示（例如未分類履歷的負責 HR） */
export const EMPTY_TEXT = '—';

const TAIPEI_TIME_ZONE = 'Asia/Taipei';

type DateInput = Date | string | number;

const dateTimeFormatter = new Intl.DateTimeFormat('en-US', {
  timeZone: TAIPEI_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

const dateFormatter = new Intl.DateTimeFormat('en-US', {
  timeZone: TAIPEI_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

function toValidDate(value: DateInput | null | undefined): Date | null {
  if (value === null || value === undefined || value === '') {
    return null;
  }
  const date = value instanceof Date ? value : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function partsOf(formatter: Intl.DateTimeFormat, date: Date): Record<string, string> {
  const parts: Record<string, string> = {};
  for (const part of formatter.formatToParts(date)) {
    parts[part.type] = part.value;
  }
  return parts;
}

/** 台北時間，格式 YYYY/MM/DD HH:mm；值為空時回傳 EMPTY_TEXT */
export function formatDateTime(value: DateInput | null | undefined): string {
  const date = toValidDate(value);
  if (!date) {
    return EMPTY_TEXT;
  }
  const p = partsOf(dateTimeFormatter, date);
  return `${p.year}/${p.month}/${p.day} ${p.hour}:${p.minute}`;
}

/**
 * 後端回傳的台北時間字串（'YYYY-MM-DD HH:MM:SS'，無時區）轉為顯示格式。
 * 不能直接 new Date(字串)，否則會被當成瀏覽器本地時間，換時區就錯。
 */
export function formatTaipeiText(value: string | null | undefined): string {
  if (value === null || value === undefined || value === '') {
    return EMPTY_TEXT;
  }
  return formatDateTime(new Date(`${value.replace(' ', 'T')}+08:00`));
}

/** 台北時間，格式 YYYY/MM/DD；值為空時回傳 EMPTY_TEXT */
export function formatDate(value: DateInput | null | undefined): string {
  const date = toValidDate(value);
  if (!date) {
    return EMPTY_TEXT;
  }
  const p = partsOf(dateFormatter, date);
  return `${p.year}/${p.month}/${p.day}`;
}
