# 同步信件：從收信信箱抓新信，逐封交給 store.import_eml（與手動匯入同一條管線）。
#
# 兩個入口共用 sync_mailbox()：
#   - P03「同步信件」按鈕：POST /api/imports/sync
#   - 每日 09:00 排程：.venv/bin/python -m backend.features.importer.sync（cron，見 docs/DEPLOY.md）
#
# - 每次抓最近 LOOKBACK_DAYS 天收到的信；已處理過的信由 processed_messages（Message-ID）去重，不會重複建立履歷。
# - 單次最多處理 MAX_PER_RUN 封「新信」（已處理過、不支援的格式不計）；超過時回報 has_more，下次同步再繼續（由舊到新處理，不會跳過）。
# - 同一時間只允許一個同步（檔案鎖，跨行程有效：按鈕與排程同時觸發時，後到的回「同步進行中」）。
# - 自動收信的 processed_messages.via 記為「自動收信」（imported_by 為空）。
from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from backend import db
from backend.core.access_log import log_access

from .mailbox import Mailbox, MailboxError, mailbox_from_env
from .service import (
    DUPLICATE,
    MAX_FILE_BYTES,
    UNREADABLE,
    UNSUPPORTED_DETAIL,
    FileResult,
    ImportSummary,
    import_one,
)
from .store import _DEFAULT

logger = logging.getLogger(__name__)

LOOKBACK_DAYS = 3
MAX_PER_RUN = 100

try:  # macOS、Linux
    import fcntl
except ImportError:  # pragma: no cover - Windows 不支援跨行程鎖，退回行程內的鎖
    fcntl = None  # type: ignore[assignment]

_thread_lock = threading.Lock()


class SyncInProgress(Exception):
    """已經有另一個同步在執行。"""


@dataclass
class SyncSummary(ImportSummary):
    has_more: bool = False
    """還有新信超過本次上限，未處理"""


@contextmanager
def sync_lock() -> Iterator[None]:
    """同一時間只允許一個同步；拿不到鎖立即拋出 SyncInProgress（不等待）。"""
    if not _thread_lock.acquire(blocking=False):
        raise SyncInProgress()
    try:
        if fcntl is None:
            yield
            return
        lock_dir = db.ROOT / "data"
        lock_dir.mkdir(parents=True, exist_ok=True)
        with open(lock_dir / ".mailbox_sync.lock", "w") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise SyncInProgress() from None
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)
    finally:
        _thread_lock.release()


def _is_new_work(result: FileResult) -> bool:
    """計入單次上限的信：已處理過的、以及每次都會重跑的「不支援的格式」不計，
    否則回溯範圍內這類信一多，就會永遠卡在同一批、處理不到後面的新信。"""
    if result.outcome == DUPLICATE:
        return False
    return not result.detail.startswith(UNSUPPORTED_DETAIL)


def sync_mailbox(
    conn: sqlite3.Connection,
    mailbox: Mailbox,
    *,
    lookback_days: int = LOOKBACK_DAYS,
    limit: int = MAX_PER_RUN,
    now: datetime | None = None,
    client: object = _DEFAULT,
) -> SyncSummary:
    """抓最近 lookback_days 天的信並匯入。呼叫端負責取得 sync_lock。信箱無法連線時拋出 MailboxError。"""
    since = (now or datetime.now(timezone.utc)) - timedelta(days=lookback_days)
    items = mailbox.list_messages(since)

    summary = SyncSummary()
    processed_new = 0
    for item in items:
        if processed_new >= limit:
            summary.has_more = True
            break
        try:
            raw = mailbox.fetch_raw(item)
        except MailboxError as err:
            summary.results.append(FileResult(item.label, UNREADABLE, str(err)))
            processed_new += 1
            continue
        if len(raw) > MAX_FILE_BYTES:
            summary.results.append(FileResult(item.label, UNREADABLE, "單封超過 10 MB"))
            processed_new += 1
            continue
        result = import_one(conn, item.label, raw, imported_by=None, client=client)
        summary.results.append(result)
        if _is_new_work(result):
            processed_new += 1
    return summary


def run_sync(
    conn: sqlite3.Connection,
    mailbox: Mailbox,
    *,
    user_id: int | None,
    ip: str | None = None,
    lookback_days: int = LOOKBACK_DAYS,
    limit: int = MAX_PER_RUN,
    client: object = _DEFAULT,
) -> SyncSummary:
    """取得鎖、同步、寫入存取紀錄（不含信件內容）。按鈕與排程共用。"""
    with sync_lock():
        summary = sync_mailbox(conn, mailbox, lookback_days=lookback_days, limit=limit, client=client)
        log_access(conn, "import_emails", user_id=user_id, target_type="mailbox_sync", ip=ip)
        conn.commit()
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="從收信信箱同步新信（每日排程用）")
    parser.add_argument("--days", type=int, default=LOOKBACK_DAYS, help=f"往前抓幾天（預設 {LOOKBACK_DAYS}）")
    parser.add_argument("--limit", type=int, default=MAX_PER_RUN, help=f"單次最多處理幾封新信（預設 {MAX_PER_RUN}）")
    parser.add_argument("--dry-run", action="store_true", help="只列出信箱中符合時間範圍的信件數，不匯入")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        mailbox = mailbox_from_env()
        if args.dry_run:
            since = datetime.now(timezone.utc) - timedelta(days=args.days)
            print(f"信箱連線成功，最近 {args.days} 天共 {len(mailbox.list_messages(since))} 封信")
            return 0
        db.init_db()
        with closing(db.get_conn()) as conn:
            summary = run_sync(conn, mailbox, user_id=None, lookback_days=args.days, limit=args.limit)
    except SyncInProgress:
        print("同步進行中，本次略過")
        return 0
    except MailboxError as err:
        print(f"同步失敗：{err}", file=sys.stderr)
        return 1

    counts = Counter(r.outcome for r in summary.results)
    print(f"同步完成：共 {len(summary.results)} 封，" + "、".join(f"{k} {v}" for k, v in counts.items()))
    if summary.has_more:
        print("  還有新信未處理（超過單次上限），下次同步會繼續")
    for r in summary.results:
        if r.outcome == UNREADABLE:
            print(f"  無法讀取：{r.detail}")  # 不印主旨或檔名，避免日誌含個資
    return 0


if __name__ == "__main__":
    sys.exit(main())
