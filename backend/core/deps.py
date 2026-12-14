# FastAPI 依賴：資料庫連線、目前使用者、角色守門（平台層，只有欣芮修改）
import sqlite3
from dataclasses import dataclass
from typing import Iterator, Optional

from fastapi import Depends, Request

from backend.core.errors import ApiError
from backend.core.session import SESSION_COOKIE, resolve_session
from backend.db import get_conn


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    # FastAPI 會在不同執行緒執行同步依賴；每個請求各自有一條連線、依序使用、請求結束就關閉，
    # 不會被兩個執行緒同時使用，所以關閉 check_same_thread 是安全的。
    conn = get_conn(request.app.state.db_path, check_same_thread=False)
    try:
        yield conn
    finally:
        conn.close()


@dataclass(frozen=True)
class CurrentUser:
    id: int
    name: str
    role: str
    department: Optional[str]


def get_current_user(request: Request, conn: sqlite3.Connection = Depends(get_db)) -> CurrentUser:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise ApiError(401, "UNAUTHORIZED", "請先登入")

    user_id = resolve_session(conn, token)
    row = conn.execute(
        "SELECT u.id, u.name, u.role, d.name AS department FROM users u "
        "LEFT JOIN departments d ON d.id = u.department_id WHERE u.id = ? AND u.is_active = 1",
        (user_id,),
    ).fetchone()
    if row is None:
        raise ApiError(401, "UNAUTHORIZED", "請重新登入")
    return CurrentUser(id=row["id"], name=row["name"], role=row["role"], department=row["department"])


def require_role(*roles: str):
    """角色不符回 403。權限只在後端判斷，前端隱藏選單只是體驗。"""

    def _dependency(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in roles:
            raise ApiError(403, "FORBIDDEN", "你沒有權限執行此操作")
        return user

    return _dependency
