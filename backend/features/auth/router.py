# 登入、登出、目前使用者 API（負責人：欣芮）
import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from backend.core.access_log import log_access
from backend.core.deps import CurrentUser, get_current_user, get_db
from backend.core.session import SESSION_COOKIE, revoke_session
from backend.features.auth import service

router = APIRouter(tags=["auth"])


class LoginRequest(BaseModel):
    # 只接受 JSON。瀏覽器的跨站表單無法送出 application/json，可防止 CSRF；
    # Cookie 另設 SameSite=Lax。
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class UserOut(BaseModel):
    id: int
    name: str
    role: str
    department: Optional[str]


def _client_ip(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


@router.post("/auth/login")
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    conn: sqlite3.Connection = Depends(get_db),
):
    result = service.login(conn, body.email, body.password, _client_ip(request))
    response.set_cookie(
        key=SESSION_COOKIE,
        value=result.token,
        httponly=True,
        secure=request.app.state.cookie_secure,
        samesite="lax",
        path="/",
    )
    return {
        "user": UserOut(
            id=result.user_id,
            name=result.name,
            role=result.role,
            department=result.department,
        )
    }


@router.post("/auth/logout", status_code=204)
def logout(
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    token = request.cookies.get(SESSION_COOKIE, "")
    revoke_session(conn, token, "登出")
    log_access(conn, "logout", user_id=user.id, ip=_client_ip(request))
    conn.commit()
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/auth/me")
def me(user: CurrentUser = Depends(get_current_user)):
    return {
        "user": UserOut(id=user.id, name=user.name, role=user.role, department=user.department)
    }
