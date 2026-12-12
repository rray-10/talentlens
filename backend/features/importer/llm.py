# 呼叫外部 AI 的唯一入口。其他程式只依賴 LLMClient 這個介面，之後要換 Claude 或本機模型只改這個檔案。
#
# 公司規定（訪談逐字稿）：應徵者資料不能丟到外部免費 AI；真的要用，至少姓名、電話、Email 要先遮掉。
# 遮罩在呼叫端（parsers/freeform.py）完成，這裡只負責送出已遮罩的文字。
from __future__ import annotations

import json
import os
import time
from typing import Any, Protocol

import httpx

from backend import db

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# 「最新 Flash-Lite」的別名：Google 改版時自動跟上；舊代碼（如 gemini-2.5-flash）新帳號會回 404。
# 2026-12 實測：flash-lite 約 1–2 秒；flash-latest 超過 2 分鐘未回應、3.5-flash 約 60 秒。
# 整理欄位不需要推理能力，用輕量版即可。要固定版本時在 .env 設 GEMINI_MODEL；
# 可填多個（逗號分隔），前一個忙碌或不可用時自動換下一個，例如 GEMINI_MODEL=gemini-3.6-flash,gemini-3.5-flash
DEFAULT_MODEL = "gemini-flash-lite-latest"
TIMEOUT_SECONDS = 120
# 503（伺服器忙）、429（太頻繁）、500 系列與逾時：等一下再試，最多 3 次
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
RETRY_DELAYS = (3, 10)


class LLMError(Exception):
    """AI 無法使用或回傳格式錯誤。呼叫端要退回「待人工補填」，不可讓整封信消失。"""


class LLMClient(Protocol):
    def extract_json(self, system: str, user: str) -> dict[str, Any]: ...


def _env(name: str) -> str | None:
    """先讀環境變數，再讀專案根目錄的 .env（不需要額外套件）。不印出、不記錄值。"""
    if os.environ.get(name):
        return os.environ[name]
    env_file = db.ROOT / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name:
                return value.strip().strip("'\"") or None
    return None


class GeminiClient:
    """model 可以是一個模型，或依序嘗試的多個模型（逗號分隔或 list）。
    一個模型忙（503）、額度用完（429）、不存在（404）或逾時，重試後仍失敗就換下一個；全部失敗才報錯。"""

    def __init__(self, api_key: str, model: str | list[str] = DEFAULT_MODEL, http: httpx.Client | None = None,
                 sleep: Any = None) -> None:
        self._api_key = api_key
        self._models = parse_models(model) or [DEFAULT_MODEL]
        self._http = http or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._sleep = sleep or time.sleep  # 測試時換成不等待
        self.last_model: str | None = None  # 最後成功的模型（給人看，不影響行為）

    @property
    def _model(self) -> str:
        return self._models[0]

    def extract_json(self, system: str, user: str) -> dict[str, Any]:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }
        errors: list[str] = []
        for model in self._models:
            try:
                response = self._post(model, body)
            except _TryNext as exc:
                errors.append(f"{model} {exc}")
                continue
            if response.status_code != 200:
                raise LLMError(f"Gemini 回應 {response.status_code}")  # 400、403 等：換模型也沒用
            self.last_model = model
            return _read_json(response)
        raise LLMError("；".join(errors) if len(errors) > 1 else f"Gemini {errors[0].split(' ', 1)[1]}")

    def _post(self, model: str, body: dict[str, Any]) -> httpx.Response:
        """同一個模型重試幾次；仍是忙碌、額度、找不到或逾時，丟 _TryNext 讓外層換下一個模型。"""
        response = None
        for attempt in range(MAX_ATTEMPTS):
            if attempt:
                self._sleep(RETRY_DELAYS[attempt - 1])
            try:
                response = self._http.post(
                    GEMINI_URL.format(model=model),
                    headers={"x-goog-api-key": self._api_key},  # 放標頭，不放網址，避免 key 出現在紀錄裡
                    json=body,
                )
            except httpx.TimeoutException:
                if attempt == MAX_ATTEMPTS - 1:
                    raise _TryNext("逾時未回應") from None
                continue
            except httpx.HTTPError as exc:
                raise LLMError(f"無法連線到 Gemini：{type(exc).__name__}") from None
            if response.status_code == 404:
                raise _TryNext("回應 404（此模型不可用）")
            if response.status_code not in RETRY_STATUS:
                return response
        assert response is not None
        raise _TryNext(f"回應 {response.status_code}")


class _TryNext(Exception):
    """這個模型暫時不能用，換下一個。"""


def parse_models(value: str | list[str] | None) -> list[str]:
    """「gemini-3.6-flash, gemini-3.5-flash」→ 兩個模型（去空白、去重複，保留順序）。"""
    items = value if isinstance(value, list) else (value or "").split(",")
    return list(dict.fromkeys(item.strip() for item in items if item.strip()))


def _read_json(response: httpx.Response) -> dict[str, Any]:
    try:
        text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text)
    except (KeyError, IndexError, ValueError) as exc:
        raise LLMError(f"Gemini 回傳格式無法解析：{type(exc).__name__}") from None
    if not isinstance(data, dict):
        raise LLMError("Gemini 回傳的不是 JSON 物件")
    return data


OLLAMA_DEFAULT_URL = "http://127.0.0.1:11434"


class OllamaClient:
    """地端模型（Ollama，/api/chat）。資料不離開這台機器；`format=json` 要求模型只輸出 JSON。
    模型名稱與網址由環境變數設定：OLLAMA_MODEL、OLLAMA_URL（預設 127.0.0.1:11434）。"""

    def __init__(self, model: str, base_url: str = OLLAMA_DEFAULT_URL, http: httpx.Client | None = None) -> None:
        self._model = model
        self._base = base_url.rstrip("/")
        self._http = http or httpx.Client(timeout=TIMEOUT_SECONDS)
        self.last_model: str | None = model

    @property
    def provider(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._model

    def extract_json(self, system: str, user: str) -> dict[str, Any]:
        body = {
            "model": self._model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        try:
            response = self._http.post(f"{self._base}/api/chat", json=body)
        except httpx.HTTPError as exc:
            raise LLMError(f"無法連線到 Ollama：{type(exc).__name__}") from None
        if response.status_code != 200:
            raise LLMError(f"Ollama 回應 {response.status_code}")
        try:
            data = json.loads(response.json()["message"]["content"])
        except (KeyError, TypeError, ValueError) as exc:
            raise LLMError(f"Ollama 回傳格式無法解析：{type(exc).__name__}") from None
        if not isinstance(data, dict):
            raise LLMError("Ollama 回傳的不是 JSON 物件")
        return data


def default_client() -> LLMClient | None:
    """選擇 AI 供應者（LLM_PROVIDER）。預設是地端（Ollama），不會自動使用雲端服務：
    - 未設定或 `ollama`：使用地端模型，需要 OLLAMA_MODEL；沒有設定模型就不用 AI。
    - `gemini`：雲端（僅供測試，需要 GEMINI_API_KEY）。
    - `none`：不使用 AI，自由格式的信標記待人工補填。
    其他值直接拋出 ValueError：拼錯時不默默換成別的供應者（避免誤打到雲端或改用非預期的模型）。
    """
    provider = (_env("LLM_PROVIDER") or "ollama").lower()
    if provider == "none":
        return None
    if provider == "gemini":
        key = _env("GEMINI_API_KEY")
        return GeminiClient(key, model=_env("GEMINI_MODEL") or DEFAULT_MODEL) if key else None
    if provider == "ollama":
        model = _env("OLLAMA_MODEL")
        return OllamaClient(model, _env("OLLAMA_URL") or OLLAMA_DEFAULT_URL) if model else None
    raise ValueError(f"LLM_PROVIDER 設定值不正確：{provider!r}（可用值：ollama、gemini、none）")


def describe(client: object | None) -> tuple[str | None, str | None]:
    """（供應者, 模型）給解析紀錄用；沒有 AI 時為 (None, None)。"""
    if client is None:
        return None, None
    if isinstance(client, OllamaClient):
        return client.provider, client.model_name
    if isinstance(client, GeminiClient):
        return "gemini", client.last_model or client._model
    return type(client).__name__, None
