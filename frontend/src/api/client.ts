// API 客戶端骨架：封裝 fetch，回傳型別化結果；失敗時拋出 ApiError
// 本次不呼叫任何真實 API，僅保留骨架。

const API_BASE_URL = '/api';

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

export interface RequestOptions {
  method?: HttpMethod;
  body?: unknown;
  /** 上傳檔案用的 multipart 內容；設定時不做 JSON 編碼，由瀏覽器自動帶上 Content-Type 與邊界 */
  formData?: FormData;
}

/**
 * API 失敗時拋出。
 * - 401：client 會先呼叫 unauthorized handler（清除使用者狀態、導向登入），再拋出。
 * - 403：只拋出，由頁面層級決定畫面（本次只定義行為，不實作 API）。
 * - 404、400 等：拋出，由呼叫端處理。
 */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

/** 收到 401 時呼叫；code 為後端錯誤碼（例如 SESSION_IDLE_TIMEOUT 代表閒置登出） */
type UnauthorizedHandler = (code: string) => void;

/**
 * 預設行為：導向 /login?next=目前網址。
 * 正式版由 AuthProvider 註冊 handler，清除登入狀態後由 RequireAuth 導向登入頁。
 */
let unauthorizedHandler: UnauthorizedHandler = () => {
  const current = window.location.pathname + window.location.search + window.location.hash;
  window.location.assign(`/login?next=${encodeURIComponent(current)}`);
};

/** 註冊 401 處理函式（例如由 auth 模組在登入後設定） */
export function setUnauthorizedHandler(handler: UnauthorizedHandler): void {
  unauthorizedHandler = handler;
}

interface ErrorBody {
  code: string;
  message: string;
}

function isErrorBody(value: unknown): value is ErrorBody {
  return (
    typeof value === 'object' &&
    value !== null &&
    'code' in value &&
    'message' in value &&
    typeof value.code === 'string' &&
    typeof value.message === 'string'
  );
}

async function readErrorBody(response: Response): Promise<ErrorBody> {
  try {
    const body: unknown = await response.json();
    if (isErrorBody(body)) {
      return body;
    }
  } catch {
    // 回應不是 JSON，使用下方的預設值
  }
  return {
    code: `HTTP_${response.status}`,
    message: response.statusText || '請求失敗',
  };
}

/**
 * 發出請求並回傳型別化的回應內容。
 * 用法：const resumes = await apiRequest<ResumeListResponse>('/resumes?page=1');
 */
export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, formData } = options;

  const headers: Record<string, string> = { Accept: 'application/json' };
  if (formData === undefined && body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }

  let requestBody: BodyInit | undefined;
  if (formData !== undefined) {
    requestBody = formData;
  } else if (body !== undefined) {
    requestBody = JSON.stringify(body);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { method, headers, body: requestBody });
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', '網路連線失敗');
  }

  if (response.ok) {
    // 204 No Content 沒有內容，呼叫端需自行以 T 標註對應型別
    if (response.status === 204) {
      return undefined as T;
    }
    return (await response.json()) as T;
  }

  const error = await readErrorBody(response);
  if (response.status === 401) {
    unauthorizedHandler(error.code);
  }
  throw new ApiError(response.status, error.code, error.message);
}

/**
 * 下載二進位檔（例如週報 PDF）。錯誤處理與 apiRequest 相同。
 * 會檢查回應的 Content-Type：拿到 HTML（例如 API 沒有接上、回到前端頁面）時直接報錯，不存成檔案。
 */
export async function apiDownload(path: string, expectedType: string): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`);
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', '網路連線失敗');
  }
  if (response.ok) {
    const type = response.headers.get('Content-Type') ?? '';
    if (!type.includes(expectedType)) {
      throw new ApiError(response.status, 'UNEXPECTED_CONTENT', 'API 回傳的不是檔案，請確認後端已啟動。');
    }
    return response.blob();
  }
  const error = await readErrorBody(response);
  if (response.status === 401) {
    unauthorizedHandler(error.code);
  }
  throw new ApiError(response.status, error.code, error.message);
}
