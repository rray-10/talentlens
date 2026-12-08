# 日誌設定（平台層，只有欣芮修改）。
# uvicorn 的存取日誌會記下完整網址，包含查詢字串；履歷搜尋的關鍵字（姓名、Email）可能出現在查詢字串中。
# 這裡把查詢字串從存取日誌移除，只保留路徑。
import logging


class StripQueryStringFilter(logging.Filter):
    """uvicorn.access 的 args 依序為 (client, method, full_path, http_version, status)；只改寫 full_path。"""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str) and "?" in args[2]:
            record.args = (args[0], args[1], args[2].split("?", 1)[0], args[3], args[4])
        return True


def install_access_log_filter() -> None:
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, StripQueryStringFilter) for f in logger.filters):
        logger.addFilter(StripQueryStringFilter())
