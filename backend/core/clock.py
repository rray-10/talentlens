# 時間一律使用台北時間（UTC+8，無日光節約），資料表以 TEXT 'YYYY-MM-DD HH:MM:SS' 儲存。
from datetime import datetime, timedelta, timezone

TAIPEI = timezone(timedelta(hours=8))
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def now() -> datetime:
    return datetime.now(TAIPEI)


def fmt(value: datetime) -> str:
    return value.astimezone(TAIPEI).strftime(TIME_FORMAT)


def now_str() -> str:
    return fmt(now())


def parse(value: str) -> datetime:
    return datetime.strptime(value, TIME_FORMAT).replace(tzinfo=TAIPEI)
