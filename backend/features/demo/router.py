# 執行模式的 API：狀態查詢（登入頁據此顯示示範按鈕）與每日重置（給排程呼叫）。
# 公司版：status 回 demo=false；reset 回 404。
import hmac
import os

from fastapi import APIRouter, Header, Request

from backend.core.errors import ApiError
from backend.features.demo.config import RESET_TOKEN_ENV, demo_data_enabled, get_mode, show_login_buttons
from backend.seed.run import reset_demo_data

router = APIRouter(tags=["demo"])


@router.get("/demo/status")
def demo_status():
    return {"mode": get_mode(), "demo": demo_data_enabled(), "loginButtons": show_login_buttons()}


@router.post("/demo/reset")
def reset(request: Request, x_demo_reset_token: str = Header(default="")):
    expected = os.environ.get(RESET_TOKEN_ENV, "")
    if not demo_data_enabled() or expected == "":
        raise ApiError(404, "NOT_FOUND", "找不到此路徑")
    if not hmac.compare_digest(x_demo_reset_token, expected):
        raise ApiError(403, "FORBIDDEN", "你沒有權限執行此操作")
    summary = reset_demo_data(request.app.state.db_path)
    return {"ok": True, **summary}
