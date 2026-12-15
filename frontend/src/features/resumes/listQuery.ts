// P03 履歷列表的網址格式（query string）。
// 首頁卡片（阿圭）、P04 上一份／下一份都依這份格式帶條件，參數名與後端 GET /api/resumes 相同。
// 多選以重複參數表示，例如 ?status=待聯繫&status=已聯繫
//
//   q              關鍵字（姓名、Email、技能、學校）
//   job            應徵職缺 id（可多個），或 unclassified（未分類，只有 admin 有資料）
//   source         來源管道（可多個）
//   match_result   配對結果（可多個）：待確認 | 符合 | 不符合 | 可轉介
//   status         流程狀態（可多個）：待聯繫 | 已聯繫 | 已安排面試 | 結案（結案包含所有結案原因）
//   include_closed true＝包含已結案；選了結案時一律包含
//   received_from  投遞日期起，YYYY-MM-DD（有投遞時間者用投遞時間，否則用收信時間）
//   received_to    投遞日期迄，YYYY-MM-DD（含當天）
//   parse_failed   true＝只看解析失敗（隱藏條件，畫面以「解析失敗 ×」標籤顯示）
//   sort           applied | name | job | source | match | status | waiting | recruiter
//   order          desc | asc
//   page           頁碼，從 1 開始
//
// 預設值不寫進網址；任一篩選條件變更時頁碼回到 1。
import type { FlowStatus, MatchFilter, ResumeListParams, ResumeSortField } from '../../api/resumes';
import { FLOW_STATUS_OPTIONS, MATCH_FILTER_OPTIONS, RESUME_SORT_FIELDS } from '../../api/resumes';
import { SOURCE_CHANNELS, type SourceChannel } from '../../lib/constants';
import { arrayParam, numberParam, stringParam, type Codec, type QueryValues } from '../../lib/query-state';

const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
/** 選了「結案」時，清單一定包含已結案的履歷（否則會查不到） */
const CLOSED_STATUS: FlowStatus = '結案';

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
  job: arrayParam<string>([]),
  source: arrayParam<SourceChannel>([], { allowed: SOURCE_CHANNELS }),
  match_result: arrayParam<MatchFilter>([], { allowed: MATCH_FILTER_OPTIONS }),
  status: arrayParam<FlowStatus>([], { allowed: FLOW_STATUS_OPTIONS }),
  include_closed: flagParam(),
  received_from: dateParam(),
  received_to: dateParam(),
  parse_failed: flagParam(),
  // 排序不屬於篩選：「清除篩選」時保留。變更排序時由呼叫端一併把 page 設回 1
  sort: oneOfParam<ResumeSortField>(RESUME_SORT_FIELDS, { resetsPage: false }),
  order: oneOfParam<'asc' | 'desc'>(['asc', 'desc'], { resetsPage: false }),
  page: numberParam(1, { resetsPage: false }),
};

export type ResumeListQuery = QueryValues<typeof RESUME_LIST_QUERY>;

export const DEFAULT_SORT: ResumeSortField = 'applied';
export const DEFAULT_ORDER = 'desc' as const;

/** 目前的條件是否包含已結案（含選了錄取／未錄取） */
export function includesClosed(values: ResumeListQuery): boolean {
  return values.include_closed || values.status.includes(CLOSED_STATUS);
}

function nonEmpty<T>(list: T[]): T[] | undefined {
  return list.length > 0 ? list : undefined;
}

/** 網址條件 → API 參數 */
export function toListParams(values: ResumeListQuery): ResumeListParams {
  const keyword = values.q.trim();
  return {
    q: keyword === '' ? undefined : keyword,
    job: nonEmpty(values.job),
    source: nonEmpty(values.source),
    match_result: nonEmpty(values.match_result),
    status: nonEmpty(values.status),
    closed: includesClosed(values) ? 'all' : undefined,
    received_from: values.received_from ?? undefined,
    received_to: values.received_to ?? undefined,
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
    values.job.length > 0 ||
    values.source.length > 0 ||
    values.match_result.length > 0 ||
    values.status.length > 0 ||
    values.received_from !== null ||
    values.received_to !== null ||
    values.parse_failed
  );
}
