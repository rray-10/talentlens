# 測試用快速登入（只限開發，上線前移除）。
# 只有環境變數 TL_DEV_QUICK_LOGIN=1 時才會註冊到 app（見 backend/app.py），不需要密碼。
# 上線前：刪除本檔，並移除 backend/app.py 的註冊、前端 features/dev/ 與登入頁的按鈕。
import sqlite3

from fastapi import APIRouter, Depends, Request, Response

from backend.core.access_log import log_access
from backend.core.deps import get_db
from backend.core.errors import ApiError
from backend.core.session import SESSION_COOKIE, create_session

router = APIRouter(tags=["dev"])

# 角色 → 種子資料的測試帳號（由 backend.seed load 建立）
QUICK_LOGIN_ACCOUNTS = {
    "admin": "admin@example.com",
    "recruiter": "recruiter@example.com",
    "manager": "manager.rd@example.com",
}


@router.post("/dev/quick-login/{role}")
def quick_login(
    role: str,
    request: Request,
    response: Response,
    conn: sqlite3.Connection = Depends(get_db),
):
    email = QUICK_LOGIN_ACCOUNTS.get(role)
    if email is None:
        raise ApiError(404, "NOT_FOUND", "沒有這個測試角色")
    row = conn.execute(
        "SELECT u.id, u.name, u.role, d.name AS department FROM users u "
        "LEFT JOIN departments d ON d.id = u.department_id WHERE u.email = ? AND u.is_active = 1",
        (email,),
    ).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", "找不到測試帳號，請先執行 python -m backend.seed load")
    token = create_session(conn, row["id"])
    log_access(conn, "login_success", user_id=row["id"], ip=request.client.host if request.client else None)
    conn.commit()
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        secure=request.app.state.cookie_secure,
        samesite="lax",
        path="/",
    )
    return {"user": {"id": row["id"], "name": row["name"], "role": row["role"], "department": row["department"]}}
