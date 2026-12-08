"""取得目前登入的使用者 ID（供首頁統計與轉寄路由使用）。

實際的登入與 Session 驗證由平台層 backend/core/deps.py 的 get_current_user 負責；
這裡只把它轉成 user id，路由與服務不需要各自處理登入。
"""

from fastapi import Depends

from backend.core.deps import CurrentUser, get_current_user


def current_user_id(user: CurrentUser = Depends(get_current_user)) -> int:
    return user.id
