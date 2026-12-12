# 附件安全檢查：內容類型、壓縮炸彈、加密、防毒（用假的 clamd 伺服器測協定）
from __future__ import annotations

import io
import socket
import struct
import threading
import zipfile

import pytest

from backend.features.importer import attachments as att

PDF = b"%PDF-1.4\n%fake pdf body\n%%EOF"


def docx(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


GOOD_DOCX = docx({"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<w:document/>"})


def test_sniff_by_content_not_extension() -> None:
    assert att.sniff_type(PDF) == "pdf"
    assert att.sniff_type(GOOD_DOCX) == "docx"
    assert att.sniff_type(b"MZ\x90\x00 executable") is None  # 偽裝成 pdf 的執行檔
    assert att.sniff_type(docx({"word/document.xml": b"x"})) is None  # 缺少 Word 必備檔案


def test_extension_must_match_content() -> None:
    kind, refused, _ = att.check_attachment(PDF, "履歷.docx")
    assert kind is None and "不符" in refused
    assert att.check_attachment(PDF, "履歷.pdf")[0] == "pdf"


def test_zip_bomb_by_size_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(att, "MAX_ZIP_UNCOMPRESSED", 1000)
    bomb = docx({"word/document.xml": b"a" * 5000, "[Content_Types].xml": b"<Types/>"})
    assert "解壓後大小" in att.zip_problem(bomb)


def test_zip_bomb_by_ratio_is_refused() -> None:
    bomb = docx({"word/document.xml": b"0" * 2_000_000, "[Content_Types].xml": b"<Types/>"})
    assert "壓縮比" in att.zip_problem(bomb)


def test_too_many_entries_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(att, "MAX_ZIP_ENTRIES", 2)
    many = docx({f"f{i}.txt": b"x" for i in range(3)})
    assert "個檔案" in att.zip_problem(many)


def test_encrypted_zip_flag_is_refused() -> None:
    data = bytearray(GOOD_DOCX)
    # 把中央目錄與本地檔頭的加密旗標設為 1
    for sig in (b"PK\x03\x04", b"PK\x01\x02"):
        index = 0
        while (index := data.find(sig, index)) != -1:
            flag = struct.unpack_from("<H", data, index + (6 if sig == b"PK\x03\x04" else 8))[0] | 1
            struct.pack_into("<H", data, index + (6 if sig == b"PK\x03\x04" else 8), flag)
            index += 4
    assert "密碼" in att.zip_problem(bytes(data))


def test_good_docx_passes() -> None:
    assert att.zip_problem(GOOD_DOCX) is None


def test_scanning_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLAMAV_ENABLED", raising=False)
    result = att.scan_bytes(PDF)
    assert result.status == "disabled"
    kind, refused, warnings = att.check_attachment(PDF, "履歷.pdf")
    assert kind == "pdf" and refused is None and any("未經防毒" in w for w in warnings)


def _fake_clamd(reply: bytes) -> tuple[str, int]:
    """假的 clamd：讀完 INSTREAM 的所有區塊後回覆 reply。"""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)

    def serve() -> None:
        conn, _ = server.accept()
        with conn:
            assert conn.recv(10) == b"zINSTREAM\0"
            while True:
                size = struct.unpack(">I", conn.recv(4))[0]
                if size == 0:
                    break
                remaining = size
                while remaining:
                    remaining -= len(conn.recv(remaining))
            conn.sendall(reply)
        server.close()

    threading.Thread(target=serve, daemon=True).start()
    return server.getsockname()


def test_clamd_clean_and_infected() -> None:
    assert att.scan_bytes(PDF, _fake_clamd(b"stream: OK\0")).status == "clean"
    infected = att.scan_bytes(PDF, _fake_clamd(b"stream: Eicar-Test-Signature FOUND\0"))
    assert infected.status == "infected" and infected.detail == "Eicar-Test-Signature"


def test_clamd_unreachable_is_error_and_attachment_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAMAV_ENABLED", "1")
    monkeypatch.setenv("CLAMD_PORT", "1")  # 沒有服務的埠號
    monkeypatch.delenv("CLAMD_SOCKET", raising=False)
    kind, refused, _ = att.check_attachment(PDF, "履歷.pdf")
    assert kind is None and "防毒掃描失敗" in refused  # 掃不到就不收（fail closed）
