"""寄信介面。目前只提供模擬模式；正式 SMTP 等 IT 提供寄件資訊後再接。

切換方式：環境變數 TALENTLENS_MAIL_MODE，預設 simulate。
"""
import os
from collections.abc import Sequence
from typing import Protocol


class MailError(Exception):
    """寄送失敗時拋出，訊息會存進 forwards.error_message 並顯示給 HR。"""


class Mailer(Protocol):
    def send(
        self,
        *,
        to: str,
        subject: str,
        body: str,
        attachments: Sequence[tuple[str, str]],  # (檔名, 伺服器上的路徑)
    ) -> None: ...


class SimulatedMailer:
    """模擬寄信：不連外網，只把內容記在 self.sent。

    fail_for 內的信箱會模擬「無法送達」，方便測試失敗與重試流程。
    """

    def __init__(self, fail_for: Sequence[str] = ()) -> None:
        self.fail_for = {addr.lower() for addr in fail_for}
        self.sent: list[dict] = []

    def send(
        self,
        *,
        to: str,
        subject: str,
        body: str,
        attachments: Sequence[tuple[str, str]],
    ) -> None:
        if to.lower() in self.fail_for:
            raise MailError("模擬：信箱無法送達")
        self.sent.append(
            {
                "to": to,
                "subject": subject,
                "body": body,
                "attachments": [name for name, _ in attachments],
            }
        )


def get_mailer() -> Mailer:
    mode = os.environ.get("TALENTLENS_MAIL_MODE", "simulate")
    if mode == "simulate":
        return SimulatedMailer()
    raise NotImplementedError("尚未設定正式寄信（SMTP），請先使用 simulate 模式")
