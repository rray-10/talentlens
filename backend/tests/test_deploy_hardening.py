import logging
import os
import stat

from backend.core.logging_setup import StripQueryStringFilter, install_access_log_filter
from backend.db import init_db


def _access_record(full_path: str) -> logging.LogRecord:
    return logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 1,
        '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:5000", "GET", full_path, "1.1", 200), None,
    )


def test_access_log_drops_query_string_but_keeps_path():
    record = _access_record("/api/resumes?q=%E7%8E%8B%E5%B0%8F%E6%98%8E&page=2")
    StripQueryStringFilter().filter(record)
    assert record.args[2] == "/api/resumes"
    assert record.getMessage() == '127.0.0.1:5000 - "GET /api/resumes HTTP/1.1" 200'


def test_access_log_without_query_is_unchanged_and_filter_is_installed_once():
    record = _access_record("/api/auth/me")
    StripQueryStringFilter().filter(record)
    assert record.args[2] == "/api/auth/me"
    install_access_log_filter()
    install_access_log_filter()
    logger = logging.getLogger("uvicorn.access")
    assert sum(isinstance(f, StripQueryStringFilter) for f in logger.filters) == 1


def test_new_database_file_is_owner_only(tmp_path):
    if os.name != "posix":
        return
    path = tmp_path / "private.db"
    init_db(path)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
