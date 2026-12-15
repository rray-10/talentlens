// 登入頁的「記住帳號」：只保存最後一次成功登入的 Email。不保存密碼、姓名、角色。
// 登出不會清除；使用者可以在登入頁按「不記住此帳號」清除。
const STORAGE_KEY = 'talentlens.lastEmail';

export function getRememberedEmail(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null; // 隱私模式或瀏覽器禁止儲存
  }
}

export function rememberEmail(email: string): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, email);
  } catch {
    // 無法儲存時忽略，不影響登入
  }
}

export function forgetEmail(): void {
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // 忽略
  }
}

/**
 * 登入成功後請瀏覽器的密碼管理員儲存帳密（Credential Management API）。
 * 只在瀏覽器支援時呼叫；使用者拒絕或不支援時忽略。密碼由瀏覽器加密保存，我們不自己存。
 */
export async function offerPasswordSave(email: string, password: string): Promise<void> {
  const PasswordCredentialCtor = (
    window as unknown as {
      PasswordCredential?: new (data: { id: string; password: string; name?: string }) => Credential;
    }
  ).PasswordCredential;
  if (PasswordCredentialCtor === undefined || typeof navigator.credentials?.store !== 'function') {
    return;
  }
  try {
    await navigator.credentials.store(new PasswordCredentialCtor({ id: email, password, name: email }));
  } catch {
    // 使用者拒絕或瀏覽器不允許，忽略
  }
}
