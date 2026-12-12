# 附件安全檢查（免費、本機執行）：
#   1. 類型：依檔案內容（檔頭）判斷，不只看副檔名。
#   2. 壓縮炸彈：DOCX 是 zip，限制檔案數、解壓後總大小、壓縮比、加密。
#   3. 防毒：ClamAV（免費開源）的 clamd 服務，用 INSTREAM 協定掃描。沒有啟用時明確標示，不假裝掃過。
from __future__ import annotations

import io
import os
import socket
import struct
import zipfile
from dataclasses import dataclass

MAX_ZIP_ENTRIES = 500
MAX_ZIP_UNCOMPRESSED = 50 * 1024 * 1024  # 解壓後總大小上限
MAX_COMPRESSION_RATIO = 100  # 單一檔案的解壓後／壓縮後大小比
SCAN_TIMEOUT_SECONDS = 15
CHUNK = 8192


def sniff_type(data: bytes) -> str | None:
    """依檔頭判斷：pdf、docx，其餘為 None。"""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = set(archive.namelist())
        except zipfile.BadZipFile:
            return None
        if "[Content_Types].xml" in names and "word/document.xml" in names:
            return "docx"
    return None


def zip_problem(data: bytes) -> str | None:
    """檢查 zip（DOCX）是否有壓縮炸彈或加密特徵。沒有問題回傳 None，否則回傳原因。"""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
    except zipfile.BadZipFile:
        return "不是有效的壓縮檔"
    if len(infos) > MAX_ZIP_ENTRIES:
        return f"壓縮檔內含 {len(infos)} 個檔案，超過上限 {MAX_ZIP_ENTRIES}"
    total = 0
    for info in infos:
        if info.flag_bits & 0x1:
            return "壓縮檔有密碼，無法檢查內容"
        total += info.file_size
        if total > MAX_ZIP_UNCOMPRESSED:
            return "解壓後大小超過上限（疑似壓縮炸彈）"
        if info.compress_size and info.file_size / info.compress_size > MAX_COMPRESSION_RATIO:
            return "壓縮比異常（疑似壓縮炸彈）"
    return None


@dataclass(frozen=True)
class ScanResult:
    status: str  # clean｜infected｜error｜disabled
    detail: str = ""


def _clamd_address() -> tuple[str, int] | str | None:
    """環境變數 CLAMD_SOCKET（Unix socket 路徑）優先，其次 CLAMD_HOST:CLAMD_PORT（預設 127.0.0.1:3310）。未啟用回傳 None。"""
    if os.environ.get("CLAMAV_ENABLED") != "1":
        return None
    socket_path = os.environ.get("CLAMD_SOCKET")
    if socket_path:
        return socket_path
    return (os.environ.get("CLAMD_HOST", "127.0.0.1"), int(os.environ.get("CLAMD_PORT", "3310")))


def scan_bytes(data: bytes, address: tuple[str, int] | str | None = None) -> ScanResult:
    """用 clamd 掃描。address 未指定時讀環境變數。連不上或回應異常一律視為 error（不存入附件）。"""
    if address is None:
        address = _clamd_address()
    if address is None:
        return ScanResult("disabled", "未啟用防毒掃描（CLAMAV_ENABLED 未設為 1）")
    try:
        if isinstance(address, str):
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        else:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        with sock:
            sock.settimeout(SCAN_TIMEOUT_SECONDS)
            sock.connect(address)
            sock.sendall(b"zINSTREAM\0")
            for start in range(0, len(data), CHUNK):
                chunk = data[start:start + CHUNK]
                sock.sendall(struct.pack(">I", len(chunk)) + chunk)
            sock.sendall(struct.pack(">I", 0))
            reply = sock.recv(4096).decode("utf-8", errors="replace").strip("\0\n ")
    except OSError as exc:
        return ScanResult("error", f"無法連線到防毒服務：{type(exc).__name__}")
    if reply.endswith("OK"):
        return ScanResult("clean")
    if reply.endswith("FOUND"):
        return ScanResult("infected", reply.removeprefix("stream: ").removesuffix(" FOUND"))
    return ScanResult("error", "防毒服務回應格式不正確")


def check_attachment(data: bytes, name: str) -> tuple[str | None, str | None, list[str]]:
    """回傳 (類型, 不收的原因, 警告)。類型只有 pdf 或 docx；不收時第二個值說明原因。"""
    warnings: list[str] = []
    kind = sniff_type(data)
    extension = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    if kind is None or extension != kind:
        return None, f"附件內容與副檔名不符或不支援：{name}", warnings
    if kind == "docx":
        problem = zip_problem(data)
        if problem:
            return None, f"附件不收（{problem}）：{name}", warnings
    scan = scan_bytes(data)
    if scan.status == "infected":
        return None, f"附件含有病毒，已不收（{scan.detail}）：{name}", warnings
    if scan.status == "error":
        return None, f"防毒掃描失敗，附件暫不收，請稍後重新匯入：{name}（{scan.detail}）", warnings
    if scan.status == "disabled":
        warnings.append(f"附件未經防毒掃描（{name}）")
    return kind, None, warnings
