# 收信信箱（同步信件、每日排程用）：「從哪裡拿信」的介面與實作。
#
#   LocalFolderMailbox  讀本機資料夾的 .eml（開發、示範用；預設 data/mailbox/）
#   GraphMailbox        Outlook／Microsoft 365，透過 Microsoft Graph API（OAuth client credentials）
#
# 只讀取，不標記已讀、不搬移、不刪除信件。拿到的原始內容交給 store.import_eml（單一管線）。
#
# 設定（環境變數或專案根目錄 .env）：
#   TL_MAILBOX=local|graph         未設定 = 尚未設定收信信箱
#   TL_MAILBOX_DIR=data/mailbox    local 用；相對路徑以專案根目錄為準
#   TL_GRAPH_TENANT_ID、TL_GRAPH_CLIENT_ID、TL_GRAPH_CLIENT_SECRET、TL_GRAPH_MAILBOX（招募信箱地址）  graph 用
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import httpx

from backend import db

from .llm import _env


class MailboxError(Exception):
    """無法連線信箱、授權失敗或回應格式錯誤。訊息不含帳密與信件內容。"""


class MailboxNotConfigured(MailboxError):
    """尚未設定收信信箱（TL_MAILBOX 未設定或設定不完整）。"""


@dataclass(frozen=True)
class MailItem:
    id: str
    """信箱內的識別（local：檔名；graph：Graph message id）"""
    label: str
    """顯示在結果中的名稱（local：檔名；graph：主旨）"""
    received_at: datetime
    """收信時間（帶時區）"""


class Mailbox(Protocol):
    def list_messages(self, since: datetime) -> list[MailItem]:
        """since 之後收到的信，由舊到新。"""
        ...

    def fetch_raw(self, item: MailItem) -> bytes:
        """原始 MIME 內容（與 .eml 檔相同）。"""
        ...


class LocalFolderMailbox:
    """把資料夾內的 .eml 當成信箱；收信時間用檔案修改時間。"""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def list_messages(self, since: datetime) -> list[MailItem]:
        if not self.folder.is_dir():
            raise MailboxError(f"找不到收信資料夾：{self.folder.name}")
        items = []
        for path in self.folder.glob("*.eml"):
            received = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
            if received >= since:
                items.append(MailItem(id=path.name, label=path.name, received_at=received))
        items.sort(key=lambda item: (item.received_at, item.id))
        return items

    def fetch_raw(self, item: MailItem) -> bytes:
        path = self.folder / item.id
        if path.parent != self.folder:  # id 只會是同一資料夾內的檔名
            raise MailboxError("信件識別不正確")
        try:
            return path.read_bytes()
        except OSError as err:
            raise MailboxError(f"無法讀取 {item.id}") from err


GRAPH_BASE = "https://graph.microsoft.com/v1.0"
GRAPH_TIMEOUT = 30.0


class GraphMailbox:
    """Outlook／Microsoft 365 招募信箱（Microsoft Graph）。

    需要公司 IT 在 Microsoft Entra ID 註冊應用程式，授與 Mail.Read（應用程式權限）並由管理員同意；
    建議再以 Application Access Policy 限制只能讀取招募信箱。

    ※ 尚未以真實信箱驗證（目前沒有公司權限）；拿到授權後請先以 `python -m backend.features.importer.sync --dry-run` 確認。
    """

    def __init__(
        self,
        tenant_id: str,
        client_id: str,
        client_secret: str,
        mailbox: str,
        http: httpx.Client | None = None,
    ) -> None:
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.mailbox = mailbox
        self.http = http or httpx.Client(timeout=GRAPH_TIMEOUT)
        self._token: str | None = None

    def _get_token(self) -> str:
        if self._token is None:
            try:
                resp = self.http.post(
                    f"https://login.microsoftonline.com/{quote(self.tenant_id)}/oauth2/v2.0/token",
                    data={
                        "grant_type": "client_credentials",
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "scope": "https://graph.microsoft.com/.default",
                    },
                )
            except httpx.HTTPError as err:
                raise MailboxError("無法連線 Microsoft 登入服務") from err
            if resp.status_code != 200:
                raise MailboxError(f"Outlook 授權失敗（HTTP {resp.status_code}）")
            token = resp.json().get("access_token")
            if not isinstance(token, str):
                raise MailboxError("Outlook 授權回應格式不正確")
            self._token = token
        return self._token

    def _get(self, url: str, params: dict[str, str] | None = None) -> httpx.Response:
        try:
            resp = self.http.get(url, params=params, headers={"Authorization": f"Bearer {self._get_token()}"})
        except httpx.HTTPError as err:
            raise MailboxError("無法連線 Outlook 信箱") from err
        if resp.status_code != 200:
            raise MailboxError(f"讀取 Outlook 信箱失敗（HTTP {resp.status_code}）")
        return resp

    def list_messages(self, since: datetime) -> list[MailItem]:
        since_utc = since.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        url: str | None = f"{GRAPH_BASE}/users/{quote(self.mailbox)}/mailFolders/inbox/messages"
        params: dict[str, str] | None = {
            "$filter": f"receivedDateTime ge {since_utc}",
            "$orderby": "receivedDateTime asc",
            "$select": "id,subject,receivedDateTime",
            "$top": "50",
        }
        items: list[MailItem] = []
        while url is not None:
            body = self._get(url, params).json()
            for message in body.get("value", []):
                try:
                    received = datetime.fromisoformat(str(message["receivedDateTime"]).replace("Z", "+00:00"))
                    items.append(
                        MailItem(id=str(message["id"]), label=str(message.get("subject") or "（無主旨）"), received_at=received)
                    )
                except (KeyError, ValueError) as err:
                    raise MailboxError("Outlook 信件清單格式不正確") from err
            next_link = body.get("@odata.nextLink")
            url = next_link if isinstance(next_link, str) else None
            params = None  # nextLink 已包含查詢參數
        return items

    def fetch_raw(self, item: MailItem) -> bytes:
        return self._get(f"{GRAPH_BASE}/users/{quote(self.mailbox)}/messages/{quote(item.id)}/$value").content


def mailbox_from_env() -> Mailbox:
    """依設定建立信箱；未設定或設定不完整時拋出 MailboxNotConfigured。"""
    kind = (_env("TL_MAILBOX") or "").strip().lower()
    if kind == "local":
        folder = Path(_env("TL_MAILBOX_DIR") or "data/mailbox")
        if not folder.is_absolute():
            folder = db.ROOT / folder
        return LocalFolderMailbox(folder)
    if kind == "graph":
        names = ("TL_GRAPH_TENANT_ID", "TL_GRAPH_CLIENT_ID", "TL_GRAPH_CLIENT_SECRET", "TL_GRAPH_MAILBOX")
        values = [_env(name) for name in names]
        if not all(values):
            raise MailboxNotConfigured("Outlook 信箱設定不完整")
        tenant_id, client_id, client_secret, address = (str(v) for v in values)
        return GraphMailbox(tenant_id, client_id, client_secret, address)
    raise MailboxNotConfigured("尚未設定收信信箱")
