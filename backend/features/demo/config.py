# 示範模式（公開示範版，部署在 Render）。只由環境變數 TL_DEMO_MODE=1 開啟；地端版不設定，所有示範專用行為都不會生效。
#   - 示範帳號（@demo.local）使用固定密碼，且不可被修改、停用、重設（見 guard.py）
#   - 啟動時自動寫入種子資料（seed load 可重複執行）
#   - 每日重置：POST /api/demo/reset，需帶 X-Demo-Reset-Token（環境變數 TL_DEMO_RESET_TOKEN）
#   - 停用匯入與匯出（見 guard.forbid_in_demo）
# 固定密碼為 CLAUDE.md 規則 7 的示範例外：只用在 @demo.local 帳號，只存在示範環境。
import os

DEMO_MODE_ENV = "TL_DEMO_MODE"
RESET_TOKEN_ENV = "TL_DEMO_RESET_TOKEN"
DEMO_DOMAIN = "@demo.local"
DEMO_PASSWORD = "TalentLens-Demo-2026"


def demo_mode_enabled() -> bool:
    return os.environ.get(DEMO_MODE_ENV) == "1"


def is_demo_email(email: str) -> bool:
    return str(email).lower().endswith(DEMO_DOMAIN)
