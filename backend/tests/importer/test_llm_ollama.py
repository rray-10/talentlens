# 地端模型（Ollama）客戶端與供應者選擇：不連真的模型，用假的 HTTP 傳輸測試
from __future__ import annotations

import json

import httpx
import pytest

from backend.features.importer import llm


def fake_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_ollama_sends_json_mode_and_parses_reply() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": json.dumps({"name": "王小明"})}})

    client = llm.OllamaClient("twil-8b-balanced:latest", "http://127.0.0.1:11434/", http=fake_client(handler))
    assert client.extract_json("系統", "使用者") == {"name": "王小明"}
    assert seen["url"] == "http://127.0.0.1:11434/api/chat"
    assert seen["body"]["format"] == "json"
    assert seen["body"]["stream"] is False
    assert seen["body"]["model"] == "twil-8b-balanced:latest"


def test_ollama_unreachable_becomes_llm_error_without_detail() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client = llm.OllamaClient("m", http=fake_client(handler))
    with pytest.raises(llm.LLMError) as err:
        client.extract_json("s", "u")
    assert "ConnectError" in str(err.value)


@pytest.mark.parametrize("content", ["不是 JSON", json.dumps(["列表"])])
def test_ollama_bad_output_is_llm_error(content: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": content}})

    with pytest.raises(llm.LLMError):
        llm.OllamaClient("m", http=fake_client(handler)).extract_json("s", "u")


def test_ollama_http_error_is_llm_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    with pytest.raises(llm.LLMError):
        llm.OllamaClient("m", http=fake_client(handler)).extract_json("s", "u")


def test_default_client_selects_by_provider(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setattr(llm.db, "ROOT", tmp_path)  # 不讀專案的 .env
    for name in ("LLM_PROVIDER", "OLLAMA_MODEL", "OLLAMA_URL", "GEMINI_API_KEY", "GEMINI_MODEL"):
        monkeypatch.delenv(name, raising=False)

    assert llm.default_client() is None  # 沒有設定模型：不用 AI

    monkeypatch.setenv("OLLAMA_MODEL", "twil-8b-balanced:latest")
    client = llm.default_client()  # 預設就是地端
    assert isinstance(client, llm.OllamaClient)
    assert llm.describe(client) == ("ollama", "twil-8b-balanced:latest")

    # 有雲端金鑰也不會自動使用
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    assert isinstance(llm.default_client(), llm.OllamaClient)

    monkeypatch.setenv("LLM_PROVIDER", "gemini")  # 只有明確指定才用雲端
    assert isinstance(llm.default_client(), llm.GeminiClient)

    monkeypatch.setenv("LLM_PROVIDER", "none")
    assert llm.default_client() is None

    monkeypatch.setenv("LLM_PROVIDER", "gemni")  # 拼錯不可默默改用別的供應者
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        llm.default_client()


def test_describe_without_ai() -> None:
    assert llm.describe(None) == (None, None)
