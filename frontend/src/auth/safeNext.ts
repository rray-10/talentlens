// 登入後 ?next= 的安全檢查：只允許站內路徑。
// 必須以單一 "/" 開頭，且不含 "//"、反斜線、"://" 或空白／控制字元（瀏覽器會把 "/\" 與 tab 等視為 "//"）。
// 不合格時回傳 null，由呼叫端改用落地頁。
export function parseSafeNext(raw: string | null): string | null {
  if (raw === null || !raw.startsWith('/')) {
    return null;
  }
  if (raw.startsWith('//') || raw.includes('://')) {
    return null;
  }
  if (/[\s\\\u0000-\u001f\u007f]/.test(raw)) {
    return null;
  }
  return raw;
}
