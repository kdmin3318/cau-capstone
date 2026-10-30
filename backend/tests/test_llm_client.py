"""Gemini 클라이언트. 실제 API는 부르지 않고 httpx.post를 가짜로 바꿔서 확인합니다."""

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.services import llm_client
from app.services.llm_client import GeminiClient, LlmError

ANSWER = '{"items": [{"index": 0, "verdict": "MET", "quote": "브랜드 A", "feedback": ""}]}'


def gemini_settings(**extra) -> Settings:
    return Settings(
        APP_ENV="local", LLM_PROVIDER="gemini", LLM_API_KEY="test-key", LLM_MODEL="gemini-test", _env_file=None, **extra
    )


def ok_body(text: str = ANSWER, finish: str = "STOP", parts: list | None = None) -> dict:
    return {"candidates": [{"content": {"parts": parts or [{"text": text}]}, "finishReason": finish}]}


@pytest.fixture
def fake_post(monkeypatch):
    """httpx.post 대신 불려서 요청을 기록하고, 정해 둔 응답(또는 예외)을 돌려줍니다."""
    calls: list[dict] = []
    reply: dict = {"status": 200, "json": ok_body(), "error": None}

    def post(url, **kwargs):
        calls.append({"url": url, **kwargs})
        if reply["error"]:
            raise reply["error"]
        return httpx.Response(reply["status"], json=reply["json"], request=httpx.Request("POST", url))

    monkeypatch.setattr(llm_client.httpx, "post", post)
    return calls, reply


def ask(client: GeminiClient):
    return client.complete_json("시스템 지시", "<criteria>…</criteria>", criteria=["브랜드"], content="브랜드 A")


def test_sends_schema_and_parses_answer(fake_post):
    calls, _ = fake_post
    reply = ask(GeminiClient(gemini_settings()))

    assert reply.data["items"][0]["verdict"] == "MET"
    assert reply.model == "gemini-test"
    req = calls[0]
    assert req["url"].endswith("/models/gemini-test:generateContent")
    assert "key=" not in req["url"]  # 키는 주소가 아니라 헤더로
    assert req["headers"]["x-goog-api-key"] == "test-key"
    body = req["json"]
    assert body["systemInstruction"]["parts"][0]["text"] == "시스템 지시"
    config = body["generationConfig"]
    assert config["temperature"] == 0
    assert config["responseMimeType"] == "application/json"
    assert config["responseSchema"] == llm_client.GEMINI_RESPONSE_SCHEMA
    assert "thinkingConfig" not in config


def test_thinking_level_only_when_set(fake_post):
    calls, _ = fake_post
    ask(GeminiClient(gemini_settings(LLM_THINKING_LEVEL="minimal")))
    assert calls[0]["json"]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "minimal"}


def test_skips_thought_parts(fake_post):
    _, reply = fake_post
    reply["json"] = ok_body(parts=[{"text": "생각 중…", "thought": True}, {"text": ANSWER}])
    assert ask(GeminiClient(gemini_settings())).data["items"][0]["quote"] == "브랜드 A"


@pytest.mark.parametrize(
    ("status", "json", "error", "message"),
    [
        (429, {"error": {"message": "quota"}}, None, "HTTP 429"),
        (200, {}, httpx.ReadTimeout("slow"), "ReadTimeout"),
        (200, {"promptFeedback": {"blockReason": "SAFETY"}}, None, "SAFETY"),
        (200, ok_body(finish="MAX_TOKENS"), None, "MAX_TOKENS"),
        (200, ok_body(text="JSON이 아님"), None, "JSON이 아닌 답"),
    ],
    ids=["rate-limit", "timeout", "blocked", "cut-off", "not-json"],
)
def test_failures_become_llm_error(fake_post, status, json, error, message):
    """실패하면 LlmError → 판정은 '제출됨'으로 두고 나중에 다시 시도 (ai_check 쪽 동작)."""
    _, reply = fake_post
    reply.update(status=status, json=json, error=error)
    with pytest.raises(LlmError, match=message):
        ask(GeminiClient(gemini_settings()))


def test_error_message_does_not_leak_key(fake_post):
    _, reply = fake_post
    reply.update(status=403, json={"error": {"message": "bad key"}})
    with pytest.raises(LlmError) as info:
        ask(GeminiClient(gemini_settings()))
    assert "test-key" not in str(info.value)


def test_gemini_needs_key_and_model():
    with pytest.raises(ValidationError):
        Settings(APP_ENV="local", LLM_PROVIDER="gemini", _env_file=None)
    with pytest.raises(ValidationError):
        gemini_settings(LLM_THINKING_LEVEL="none")  # 허용 값: minimal/low/medium/high 또는 빈 값


def test_get_client_picks_gemini(monkeypatch):
    monkeypatch.setattr(llm_client, "get_settings", lambda: gemini_settings())
    assert isinstance(llm_client.get_client(), GeminiClient)
