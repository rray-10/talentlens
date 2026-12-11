# 自動收信：每天排程一次，另有手動「立即抓信」按鈕，兩者都呼叫 fetch_mailbox()。
#
# 流程：信件來源（之後接 Outlook／Microsoft Graph）把新信下載成 .eml 放進收件資料夾
#       → 逐封走 store.import_eml()（與命令列匯入相同：分類、去重、解析、比對職缺）
#       → 處理完成的信從收件資料夾刪除（原檔已由 store 另存到 data/emails/raw，
#         收件資料夾不留副本，永久刪除履歷時才不會殘留個資）。
# 處理失敗、尚不支援的格式、找不到原應徵信的追問、讀不出來的檔案：留在收件資料夾，下次再試。
# 處理失敗已達重試上限（store 會回「已處理過」）：移到 inbox/failed/，結果標示「重試已達上限」，
# 由 HR 手動處理；不刪除，因為資料庫沒有對應的履歷，刪了信就等於消失。
#
# 之前 AI 解析失敗的履歷（store.reparse_failed）每天最多重新解析一次：當天第一次抓信才做，
# 不論排程或手動觸發。避免一天內多次抓信時重複把（已遮罩的）資料送給外部 AI。
# 「今天做過」只記在記憶體，後端重開後當天可能多做一次。
# 每筆履歷重新解析失敗滿 MAX_REPARSE_ATTEMPTS 次後就不再送 AI；次數記在 data/emails/reparse_attempts.json
# （只有履歷 id 與次數，不含個資；已在 .gitignore 排除）。檔案遺失或損毀時次數歸零。
#
# 手動「立即抓信」在背景執行（start_background），API 立即回應，前端輪詢 status()；
# 每日排程直接呼叫 fetch_mailbox()。兩者都會更新最近一次的抓信狀態（只存在記憶體，後端重開即清空）。
#
# 尚未接 Outlook 前，把 .eml 放進收件資料夾即可測試整個流程（只用假資料，見 CLAUDE.md 規則 13）。
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from collections import Counter
from contextlib import closing
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Protocol

from backend import db
from backend.core import clock
from backend.db import get_conn

from . import store
from .eml import read_eml
from .llm import LLMClient, default_client

logger = logging.getLogger(__name__)

# 這些結果代表信件已完整處理（原檔已另存），可從收件資料夾移除
DONE_OUTCOMES = {"新增", "重複投遞", "已處理過", "非應徵信", "追問"}
UNREADABLE = "無法讀取"
GAVE_UP = "重試已達上限"
FAILED_DIR = "failed"  # inbox 底下的子資料夾；glob("*.eml") 不會再掃到

# 沒處理完的信：給 HR 看的原因（結果名稱來自 store.import_eml）
PROBLEM_REASONS = {
    "不支援的格式": "無法辨識信件格式（不是已支援的人力平台格式，也不符合內推或自薦的主旨格式），請手動處理",
    "追問（找不到原應徵信）": "應徵者的追問信，找不到原本的應徵信；原應徵信匯入後會自動掛回",
    "處理失敗": "寫入資料時發生錯誤，下次抓信會自動重試",
    UNREADABLE: "檔案無法讀取，可能不是有效的信件檔，請確認後手動處理",
    GAVE_UP: "多次處理失敗，已移到收件資料夾的 failed/，請手動處理",
}
DEFAULT_REASON = "尚未完成處理，下次抓信會再試"

MAX_REPARSE_ATTEMPTS = 3


class MailSource(Protocol):
    """信件來源：把尚未下載的新信存成 .eml 放進 inbox，回傳下載的封數。"""

    def download(self, inbox: Path) -> int: ...


class FetchRunningError(RuntimeError):
    """已有一次抓信正在進行（排程與手動按鈕同時觸發）。"""


@dataclass
class Problem:
    """沒處理完的一封信。只回給有權限的 HR，不寫進存取紀錄。"""

    file_name: str  # 收件資料夾中的檔名；重試已達上限時為 failed/ 裡的檔名
    outcome: str
    reason: str
    subject: str | None = None


@dataclass
class FetchSummary:
    downloaded: int = 0
    outcomes: Counter[str] = field(default_factory=Counter)
    reparsed: int = 0
    kept: int = 0  # 留在收件資料夾、下次再試的封數
    gave_up: int = 0  # 重試已達上限、移到 inbox/failed/ 的封數
    problems: list[Problem] = field(default_factory=list)

    def add_problem(self, file_name: str, outcome: str, subject: str | None) -> None:
        reason = PROBLEM_REASONS.get(outcome, DEFAULT_REASON)
        self.problems.append(Problem(file_name, outcome, reason, subject or None))

    @property
    def total(self) -> int:
        return sum(self.outcomes.values())


MANUAL = "手動"
SCHEDULED = "排程"


@dataclass(frozen=True)
class FetchStatus:
    """最近一次抓信的狀態。summary 只在成功完成後才有值。"""

    running: bool = False
    trigger: str | None = None  # 手動／排程
    started_at: str | None = None
    finished_at: str | None = None
    failed: bool = False
    summary: FetchSummary | None = None


def inbox_dir() -> Path:
    """收件資料夾：預設 data/emails/inbox（已在 .gitignore 排除）；可用 TL_MAIL_INBOX 指定。"""
    configured = os.environ.get("TL_MAIL_INBOX")
    return Path(configured) if configured else db.ROOT / "data" / "emails" / "inbox"


_lock = threading.Lock()  # 同時只跑一次；背景執行時由工作執行緒釋放
_last_reparse: date | None = None  # 上次重新解析的日期（台北時間）；只在持有 _lock 時讀寫
_status = FetchStatus()
_status_lock = threading.Lock()  # 保護 _status 的讀寫


def status() -> FetchStatus:
    with _status_lock:
        return _status


def _set_status(**changes: object) -> None:
    global _status
    with _status_lock:
        _status = replace(_status, **changes)  # type: ignore[arg-type]


def fetch_mailbox(
    conn: sqlite3.Connection,
    *,
    trigger: str = SCHEDULED,
    inbox: Path | None = None,
    source: MailSource | None = None,
    client: LLMClient | None | object = store._DEFAULT,
) -> FetchSummary:
    """抓信一次並等它完成。同時間只允許一次，正在進行時丟出 FetchRunningError。"""
    if not _lock.acquire(blocking=False):
        raise FetchRunningError("正在抓信中，請稍後再試")
    try:
        return _run_tracked(conn, trigger, inbox or inbox_dir(), source, client)
    finally:
        _lock.release()


def start_background(db_path: Path, *, trigger: str = MANUAL) -> None:
    """在背景執行緒抓信，立即返回；進度與結果用 status() 查詢。正在進行時丟出 FetchRunningError。"""
    if not _lock.acquire(blocking=False):
        raise FetchRunningError("正在抓信中，請稍後再試")
    # 先標示為進行中，避免前端在執行緒啟動前查到上一次的結果
    _set_status(running=True, trigger=trigger, started_at=clock.now_str(), finished_at=None, failed=False, summary=None)

    def work() -> None:
        try:
            with closing(get_conn(db_path)) as conn:  # 連線在工作執行緒內建立與使用
                _run_tracked(conn, trigger, inbox_dir(), None, store._DEFAULT)
        except Exception:
            logger.exception("背景抓信失敗")
        finally:
            _lock.release()

    try:
        threading.Thread(target=work, name="fetch-now", daemon=True).start()
    except Exception:
        _set_status(running=False, finished_at=clock.now_str(), failed=True)
        _lock.release()
        raise


def wait_idle(timeout: float) -> bool:
    """等目前的抓信結束（測試與關機用）。逾時回傳 False。"""
    if not _lock.acquire(timeout=timeout):
        return False
    _lock.release()
    return True


def _run_tracked(
    conn: sqlite3.Connection, trigger: str, inbox: Path, source: MailSource | None, client: LLMClient | None | object
) -> FetchSummary:
    _set_status(running=True, trigger=trigger, started_at=clock.now_str(), finished_at=None, failed=False, summary=None)
    try:
        summary = _run(conn, inbox, source, client)
    except Exception:
        _set_status(running=False, finished_at=clock.now_str(), failed=True)
        raise
    _set_status(running=False, finished_at=clock.now_str(), summary=summary)
    return summary


def _run(
    conn: sqlite3.Connection, inbox: Path, source: MailSource | None, client: LLMClient | None | object
) -> FetchSummary:
    inbox.mkdir(parents=True, exist_ok=True)
    summary = FetchSummary()
    if source is not None:
        summary.downloaded = source.download(inbox)
    if client is store._DEFAULT:
        client = default_client()

    readable: list[tuple[Path, bytes, str]] = []
    for path in sorted(inbox.glob("*.eml")):
        raw = path.read_bytes()
        try:
            subject = read_eml(raw).subject
        except Exception:  # 壞檔不能擋住其他信；留在資料夾讓 HR 處理
            logger.warning("收件資料夾有無法讀取的檔案")
            summary.outcomes[UNREADABLE] += 1
            summary.kept += 1
            summary.add_problem(path.name, UNREADABLE, None)
            continue
        readable.append((path, raw, subject))

    # 依投遞時間由早到晚（與 store.import_folder 相同），重複投遞時最早那次才是主要那筆
    readable.sort(key=lambda item: store._effective_time(item[1]))
    for path, raw, subject in readable:
        result = store.import_eml(conn, raw, None, client)  # imported_by=None → via「自動收信」
        if result.outcome == "已處理過" and _gave_up(conn, result.message_id):
            summary.outcomes[GAVE_UP] += 1
            summary.gave_up += 1
            moved = _move_to_failed(path, inbox)
            summary.add_problem(f"{FAILED_DIR}/{moved.name}", GAVE_UP, subject)
            continue
        summary.outcomes[result.outcome] += 1
        if result.outcome in DONE_OUTCOMES:
            path.unlink(missing_ok=True)
        else:
            summary.kept += 1
            summary.add_problem(path.name, result.outcome, subject)

    global _last_reparse
    today = clock.now().date()
    if _last_reparse != today:
        attempts = _load_attempts()
        try:
            gave_up = {rid for rid, n in attempts.items() if n >= MAX_REPARSE_ATTEMPTS}
            fixed = store.reparse_failed(
                conn, client, exclude=gave_up, on_failed=lambda rid: _count_failure(attempts, rid)
            )
            for rid in fixed:
                attempts.pop(rid, None)
            summary.reparsed = len(fixed)
            _last_reparse = today
        except Exception:  # 補解析失敗不影響已匯入的信；當天下次抓信再試
            logger.exception("重新解析之前失敗的履歷時發生錯誤")
        finally:
            _save_attempts(attempts)  # 中途出錯也保留已累計的次數
    return summary


def _gave_up(conn: sqlite3.Connection, message_id: str) -> bool:
    """store 對「處理失敗且已重試 MAX_RETRY 次」的信也回「已處理過」，這裡分辨出來。"""
    row = conn.execute(
        "SELECT kind, retry_count FROM processed_messages WHERE message_id = ?", (message_id,)
    ).fetchone()
    return row is not None and row["kind"] == "處理失敗" and row["retry_count"] >= store.MAX_RETRY


def _move_to_failed(path: Path, inbox: Path) -> Path:
    folder = inbox / FAILED_DIR
    folder.mkdir(exist_ok=True)
    target = folder / path.name
    n = 1
    while target.exists():  # 同名不覆蓋
        target = folder / f"{path.stem}-{n}{path.suffix}"
        n += 1
    path.rename(target)
    logger.warning("有信件處理失敗已達重試上限，已移到 %s/", FAILED_DIR)
    return target


def _attempts_path() -> Path:
    return db.ROOT / "data" / "emails" / "reparse_attempts.json"


def _load_attempts() -> dict[int, int]:
    """履歷 id → 重新解析失敗次數。檔案不存在或損毀時視為全部 0 次。"""
    path = _attempts_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {int(k): int(v) for k, v in data.items()}
    except (ValueError, AttributeError):
        logger.warning("重新解析次數檔損毀，次數歸零")
        return {}


def _save_attempts(attempts: dict[int, int]) -> None:
    path = _attempts_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({str(k): v for k, v in sorted(attempts.items())}), encoding="utf-8")
    tmp.replace(path)  # 先寫暫存檔再取代，避免寫到一半損毀


def _count_failure(attempts: dict[int, int], resume_id: int) -> None:
    attempts[resume_id] = attempts.get(resume_id, 0) + 1
    if attempts[resume_id] == MAX_REPARSE_ATTEMPTS:
        logger.warning("履歷 #%s 重新解析已失敗 %s 次，之後不再自動送 AI", resume_id, MAX_REPARSE_ATTEMPTS)
