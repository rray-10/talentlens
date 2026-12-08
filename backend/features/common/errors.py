"""共用的業務錯誤。服務層拋出這些錯誤，路由層轉成對應的 HTTP 狀態碼。"""


class AppError(Exception):
    """可直接顯示給使用者的錯誤。"""

    status_code = 400


class Forbidden(AppError):
    status_code = 403


class NotFound(AppError):
    status_code = 404


class Conflict(AppError):
    status_code = 409


class InvalidInput(AppError):
    status_code = 422
