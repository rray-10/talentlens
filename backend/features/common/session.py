"""取得目前登入的使用者。

目前登入功能（API A）尚未完成，這裡先回傳 401，避免誤以為已經有驗證。
登入完成後，只需要把 current_user_id 換成真正從 Session／JWT 取得使用者的實作，
路由與服務不需要修改。測試時用 dependency_overrides 注入使用者。
"""

from fastapi import HTTPException, status


def current_user_id() -> int:
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="登入功能尚未完成",
    )
