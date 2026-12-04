// URL query string 狀態 hook：搜尋、篩選、排序、頁碼都寫在網址上
import { useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';

/** 頁碼參數的 key；任一篩選條件變更時會被重設為 1 */
const PAGE_KEY = 'page';

export interface Codec<T> {
  readonly defaultValue: T;
  /** 變更此參數時是否把頁碼重設為 1（篩選為 true；頁碼與排序為 false） */
  readonly resetsPage: boolean;
  /** 從網址讀出值；網址沒有或格式錯誤時回傳預設值 */
  parse(raw: readonly string[]): T;
  /** 轉成網址參數值（只會在非預設值時呼叫） */
  serialize(value: T): readonly string[];
  equals(a: T, b: T): boolean;
}

export interface ParamOptions {
  resetsPage?: boolean;
}

export type QuerySchema = Record<string, Codec<unknown>>;
export type QueryValues<S extends QuerySchema> = {
  [K in keyof S]: S[K] extends Codec<infer T> ? T : never;
};
export type QueryPatch<S extends QuerySchema> = Partial<QueryValues<S>>;

export function stringParam(defaultValue: string, options: ParamOptions = {}): Codec<string> {
  return {
    defaultValue,
    resetsPage: options.resetsPage ?? true,
    parse: (raw) => (raw.length > 0 && raw[0] !== '' ? raw[0] : defaultValue),
    serialize: (value) => [value],
    equals: (a, b) => a === b,
  };
}

export function numberParam(defaultValue: number, options: ParamOptions = {}): Codec<number> {
  return {
    defaultValue,
    resetsPage: options.resetsPage ?? true,
    parse: (raw) => {
      const text = raw.length > 0 ? raw[0] : '';
      const value = text === '' ? Number.NaN : Number(text);
      return Number.isSafeInteger(value) && value >= 0 ? value : defaultValue;
    },
    serialize: (value) => [String(value)],
    equals: (a, b) => a === b,
  };
}

/** 多選參數，例如 ?status=面試中&status=已錄取；options.allowed 會過濾掉不合法的值 */
export function arrayParam<T extends string>(
  defaultValue: readonly T[],
  options: ParamOptions & { allowed?: readonly T[] } = {},
): Codec<T[]> {
  const allowed: readonly string[] | undefined = options.allowed;
  return {
    defaultValue: [...defaultValue],
    resetsPage: options.resetsPage ?? true,
    parse: (raw) =>
      raw.filter((v) => v !== '' && (allowed === undefined || allowed.includes(v))) as T[],
    serialize: (value) => [...value],
    equals: (a, b) => a.length === b.length && a.every((v, i) => v === b[i]),
  };
}

function parseQuery(schema: QuerySchema, params: URLSearchParams): Record<string, unknown> {
  const values: Record<string, unknown> = {};
  for (const key of Object.keys(schema)) {
    values[key] = schema[key].parse(params.getAll(key));
  }
  return values;
}

function applyPatch(
  schema: QuerySchema,
  prev: URLSearchParams,
  patch: Record<string, unknown>,
): URLSearchParams {
  const current = parseQuery(schema, prev);

  const changedKeys = Object.keys(patch).filter((key) => {
    const codec = schema[key];
    return codec !== undefined && !codec.equals(current[key], patch[key]);
  });

  const shouldResetPage =
    PAGE_KEY in schema &&
    !(PAGE_KEY in patch) &&
    changedKeys.some((key) => schema[key].resetsPage);

  const finalPatch: Record<string, unknown> = shouldResetPage
    ? { ...patch, [PAGE_KEY]: 1 }
    : patch;

  const next = new URLSearchParams(prev);
  for (const key of Object.keys(finalPatch)) {
    const codec = schema[key];
    if (codec === undefined) {
      continue;
    }
    const value = finalPatch[key];
    next.delete(key);
    // 預設值不寫進網址
    if (!codec.equals(value, codec.defaultValue)) {
      for (const text of codec.serialize(value)) {
        next.append(key, text);
      }
    }
  }
  return next;
}

export interface QueryStateApi<S extends QuerySchema> {
  values: QueryValues<S>;
  /** 一次更新多個參數；含篩選條件變更時頁碼自動回到 1（除非同時指定 page） */
  setValues: (patch: QueryPatch<S>) => void;
  setValue: <K extends keyof S & string>(key: K, value: QueryValues<S>[K]) => void;
  /** 清除所有篩選條件（resetsPage 為 true 的參數），回到預設值 */
  clearFilters: () => void;
}

/**
 * 型別安全的 URL 參數狀態。
 * 用法：const { values, setValue } = useQueryState({ keyword: stringParam(''), page: numberParam(1, { resetsPage: false }) });
 */
export function useQueryState<S extends QuerySchema>(schema: S): QueryStateApi<S> {
  const [searchParams, setSearchParams] = useSearchParams();

  const setValues = useCallback(
    (patch: QueryPatch<S>) => {
      setSearchParams((prev) => applyPatch(schema, prev, patch as Record<string, unknown>));
    },
    [schema, setSearchParams],
  );

  const setValue = useCallback(
    <K extends keyof S & string>(key: K, value: QueryValues<S>[K]) => {
      setSearchParams((prev) => applyPatch(schema, prev, { [key]: value }));
    },
    [schema, setSearchParams],
  );

  const clearFilters = useCallback(() => {
    const patch: Record<string, unknown> = {};
    for (const key of Object.keys(schema)) {
      if (schema[key].resetsPage) {
        patch[key] = schema[key].defaultValue;
      }
    }
    setSearchParams((prev) => applyPatch(schema, prev, patch));
  }, [schema, setSearchParams]);

  return {
    values: parseQuery(schema, searchParams) as QueryValues<S>,
    setValues,
    setValue,
    clearFilters,
  };
}
