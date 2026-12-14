// P03 履歷列表的網址格式（query string）。
// 首頁卡片（阿圭）、P04 上一份／下一份、P05 已封存（欣芮）都依這份格式帶條件，參數名與後端 GET /api/resumes 相同：
//
//   q              關鍵字（姓名、Email、技能、學校）
//   job            職缺 id，或 unclassified（未分類，只有 admin 有資料）
//   source         來源管道，如「A 人力銀行」
//   match_result   配對結果：待確認 | 符合 | 不符合
//   stage          流程階段：待聯繫 | 已聯繫 | 已安排面試 | 錄取 | 未錄取
//   received_from  收信日期起，YYYY-MM-DD
//   received_to    收信日期迄，YYYY-MM-DD（含當天）
//   exp_min        年資下限（整數 0–50）
//   exp_max        年資上限（整數 0–50）
//   parse_failed   true＝只看解析失敗（隱藏條件，畫面以「解析失敗 ×」標籤顯示）
//   sort           received_at | name | job | source | education | experience | result | recruiter
//   order          desc | asc
//   page           頁碼，從 1 開始
//
// 例：/resumes?match_result=待確認、/resumes?received_from=2026-12-07&received_to=2026-12-07、/resumes?parse_failed=true
// 預設值不寫進網址；任一篩選條件變更時頁碼回到 1。
import type { MatchResult, ResumeListParams, ResumeSortField, ResumeStage } from '../../api/resumes';
import { MATCH_RESULT_OPTIONS, RESUME_SORT_FIELDS, RESUME_STAGE_OPTIONS } from '../../api/resumes';
import { SOURCE_CHANNELS, type SourceChannel } from '../../lib/constants';
import { numberParam, stringParam, type Codec, type QueryValues } from '../../lib/query-state';

const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

/** 只接受清單內的值，其餘視為未設定 */
function oneOfParam<T extends string>(
  allowed: readonly T[],
  options: { resetsPage?: boolean } = {},
): Codec<T | null> {
  return {
    defaultValue: null,
    resetsPage: options.resetsPage ?? true,
    parse: (raw) => {
      const value = raw[0];
      return value !== undefined && (allowed as readonly string[]).includes(value)
        ? (value as T)
        : null;
    },
    serialize: (value) => (value === null ? [] : [value]),
    equals: (a, b) => a === b,
  };
}

function optionalIntParam(min: number, max: number): Codec<number | null> {
  return {
    defaultValue: null,
    resetsPage: true,
    parse: (raw) => {
      const text = raw[0] ?? '';
      const value = text === '' ? Number.NaN : Number(text);
      return Number.isInteger(value) && value >= min && value <= max ? value : null;
    },
    serialize: (value) => (value === null ? [] : [String(value)]),
    equals: (a, b) => a === b,
  };
}

function dateParam(): Codec<string | null> {
  return {
    defaultValue: null,
    resetsPage: true,
    parse: (raw) => {
      const value = raw[0];
      return value !== undefined && DATE_PATTERN.test(value) ? value : null;
    },
    serialize: (value) => (value === null ? [] : [value]),
    equals: (a, b) => a === b,
  };
}

function flagParam(): Codec<boolean> {
  return {
    defaultValue: false,
    resetsPage: true,
    parse: (raw) => raw[0] === 'true',
    serialize: (value) => (value ? ['true'] : []),
    equals: (a, b) => a === b,
  };
}

export const RESUME_LIST_QUERY = {
  q: stringParam(''),
  job: stringParam(''),
  source: oneOfParam<SourceChannel>(SOURCE_CHANNELS),
  match_result: oneOfParam<MatchResult | 'referrable'>([...MATCH_RESULT_OPTIONS, 'referrable']),
  include_closed: flagParam(),
  stage: oneOfParam<ResumeStage>(RESUME_STAGE_OPTIONS),
  received_from: dateParam(),
  received_to: dateParam(),
  exp_min: optionalIntParam(0, 50),
  exp_max: optionalIntParam(0, 50),
  parse_failed: flagParam(),
  // 排序不屬於篩選：「清除篩選」時保留。變更排序時由呼叫端一併把 page 設回 1
  sort: oneOfParam<ResumeSortField>(RESUME_SORT_FIELDS, { resetsPage: false }),
  order: oneOfParam<'asc' | 'desc'>(['asc', 'desc'], { resetsPage: false }),
  page: numberParam(1, { resetsPage: false }),
};

export type ResumeListQuery = QueryValues<typeof RESUME_LIST_QUERY>;

export const DEFAULT_SORT: ResumeSortField = 'received_at';
export const DEFAULT_ORDER = 'desc' as const;

/** 網址條件 → API 參數 */
export function toListParams(values: ResumeListQuery): ResumeListParams {
  const keyword = values.q.trim();
  return {
    q: keyword === '' ? undefined : keyword,
    job: values.job === '' ? undefined : values.job,
    source: values.source ?? undefined,
    match_result: values.match_result ?? undefined,
    closed: values.include_closed ? 'all' : undefined,
    stage: values.stage ?? undefined,
    received_from: values.received_from ?? undefined,
    received_to: values.received_to ?? undefined,
    exp_min: values.exp_min ?? undefined,
    exp_max: values.exp_max ?? undefined,
    parse_failed: values.parse_failed || undefined,
    sort: values.sort ?? undefined,
    order: values.order ?? undefined,
    page: values.page > 1 ? values.page : undefined,
  };
}

/** 是否有任一篩選條件（含關鍵字與隱藏條件）；決定「清除篩選」是否顯示 */
export function hasActiveFilters(values: ResumeListQuery): boolean {
  return (
    values.q.trim() !== '' ||
    values.job !== '' ||
    values.source !== null ||
    values.match_result !== null ||
    values.stage !== null ||
    values.received_from !== null ||
    values.received_to !== null ||
    values.exp_min !== null ||
    values.exp_max !== null ||
    values.parse_failed
  );
}
