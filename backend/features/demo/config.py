# 執行模式（同一份程式碼，靠環境變數 TL_MODE 切換）：
#   company       公司版（地端）：真實帳號，沒有示範功能。預設值。
#   demo          公開示範版（Render）：示範帳號、登入頁顯示示範按鈕、每日重置。
#   presentation  發表版（Render）：示範帳號與每日重置，但登入頁不顯示按鈕，要手動輸入帳密。
# 示範帳號（@demo.local）使用固定密碼、不可修改（見 guard.py）；匯入與匯出在示範類模式停用。
# 固定密碼是 CLAUDE.md 規則 7 的示範例外，只用在 @demo.local 帳號，只存在示範類模式。
import os

MODE_ENV = "TL_MODE"
RESET_TOKEN_ENV = "TL_DEMO_RESET_TOKEN"
DEMO_DOMAIN = "@demo.local"
DEMO_PASSWORD = "demo-admin2026"
MODES = ("company", "demo", "presentation")


def get_mode() -> str:
    mode = os.environ.get(MODE_ENV, "company").strip().lower()
    if mode not in MODES:
        raise RuntimeError(f"TL_MODE 必須是 {' / '.join(MODES)} 之一，目前是：{mode}")
    return mode


def demo_data_enabled() -> bool:
    """示範資料與鎖定：demo 與 presentation 都開啟。"""
    return get_mode() in ("demo", "presentation")


def show_login_buttons() -> bool:
    """登入頁的示範按鈕：只有 demo 模式顯示；presentation 要手動輸入帳密。"""
    return get_mode() == "demo"


def is_demo_email(email: str) -> bool:
    return str(email).lower().endswith(DEMO_DOMAIN)
