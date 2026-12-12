"""匯入測試的共同設定：每個測試開始前清掉會影響匯入行為的環境變數。

本機 .env 或開發者的 shell 可能設定了 AI、防毒、開發用紀錄等選項；如果不清掉，
測試結果會因機器而異（例如某個測試意外打到雲端，或防毒掃描實際連到本機 clamd）。
需要某個設定的測試，應該自己用 monkeypatch.setenv 設定。
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

IMPORTER_ENV = (
    "LLM_PROVIDER",
    "OLLAMA_MODEL",
    "OLLAMA_URL",
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "CLAMAV_ENABLED",
    "CLAMD_HOST",
    "CLAMD_PORT",
    "CLAMD_SOCKET",
    "TL_DEV_PARSE_LOG",
)


@pytest.fixture(autouse=True)
def _isolate_importer_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in IMPORTER_ENV:
        monkeypatch.delenv(name, raising=False)
    yield
