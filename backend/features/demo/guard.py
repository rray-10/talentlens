# 示範資料的鎖定與功能停用。公司版（TL_MODE=company）不受影響。
from backend.core.errors import ApiError
from backend.features.demo.config import demo_data_enabled, is_demo_email


def ensure_account_editable(email: str) -> None:
    """示範帳號不可改名、改角色、停用、啟用或重設密碼。"""
    if demo_data_enabled() and is_demo_email(email):
        raise ApiError(403, "FORBIDDEN", "示範帳號已鎖定，不能修改")


def forbid_in_demo() -> None:
    """示範類模式不開放的功能（檔案匯入、匯出）。"""
    if demo_data_enabled():
        raise ApiError(403, "FORBIDDEN", "示範版不開放此操作")
