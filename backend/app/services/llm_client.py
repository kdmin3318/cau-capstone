"""AI 제공사 호출. 제공사·모델이 아직 미정이라 설정(LLM_PROVIDER)으로 바꿔 끼웁니다.

모든 제공사는 같은 일을 합니다: 시스템 지시 + 사용자 글을 보내고, JSON 글자를 돌려받음.
판정 규칙과 프롬프트는 services/ai_check.py에 있습니다.
"""

import json
import re
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings


class LlmError(Exception):
    """호출 실패, 시간 초과, 형식이 틀린 답. 판정은 '제출됨'으로 두고 나중에 다시 시도합니다."""


@dataclass
class LlmReply:
    data: dict
    model: str


class LlmClient(Protocol):
    model: str

    def complete_json(self, system: str, user: str, *, criteria: list[str], content: str) -> LlmReply: ...


def parse_json(text: str) -> dict:
    """```json ... ``` 으로 감싸서 오는 경우도 받아 줍니다."""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise LlmError(f"JSON이 아닌 답: {text[:200]}") from e
    if not isinstance(data, dict):
        raise LlmError("JSON 객체가 아닌 답")
    return data


class AnthropicClient:
    def __init__(self, s: Settings):
        self.model = s.LLM_MODEL
        self._key = s.LLM_API_KEY
        self._timeout = s.LLM_TIMEOUT_SECONDS

    def complete_json(self, system: str, user: str, *, criteria: list[str], content: str) -> LlmReply:
        try:
            r = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": self._key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={
                    "model": self.model,
                    "max_tokens": 2000,
                    "temperature": 0,
                    "system": system,
                    "messages": [{"role": "user", "content": user}],
                },
                timeout=self._timeout,
            )
            r.raise_for_status()
            text = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
        except (httpx.HTTPError, ValueError) as e:
            raise LlmError(f"Anthropic 호출 실패: {type(e).__name__}") from e
        return LlmReply(parse_json(text), self.model)


class OpenAICompatibleClient:
    def __init__(self, s: Settings):
        self.model = s.LLM_MODEL
        self._key = s.LLM_API_KEY
        self._timeout = s.LLM_TIMEOUT_SECONDS
        self._base = (s.LLM_BASE_URL or "https://api.openai.com/v1").rstrip("/")

    def complete_json(self, system: str, user: str, *, criteria: list[str], content: str) -> LlmReply:
        try:
            r = httpx.post(
                f"{self._base}/chat/completions",
                headers={"Authorization": f"Bearer {self._key}"},
                json={
                    "model": self.model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                },
                timeout=self._timeout,
            )
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as e:
            raise LlmError(f"OpenAI 호환 API 호출 실패: {type(e).__name__}") from e
        return LlmReply(parse_json(text), self.model)


_WORD = re.compile(r"[0-9A-Za-z가-힣]{2,}")
# 조사·어미를 대충 떼어 내서 "브랜드마다" → "브랜드" 처럼 비교 (가짜 AI 전용)
_SUFFIXES = ("마다", "에서", "으로", "에게", "까지", "부터", "이랑", "하고", "은", "는", "이", "가", "을", "를", "와", "과", "의", "도", "로", "에")


def _stem(word: str) -> str:
    for suf in _SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 2:
            return word[: -len(suf)]
    return word


class FakeClient:
    """키 없이 화면을 붙여 볼 수 있는 개발용 가짜 AI. 실제 판단력은 없습니다.

    조건의 단어 절반 이상이 들어간 줄이 본문에 있으면 '충족'(그 줄을 인용), 없으면 '미충족'.
    """

    model = "fake-keyword-v1"

    def complete_json(self, system: str, user: str, *, criteria: list[str], content: str) -> LlmReply:
        lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
        items = []
        for i, criterion in enumerate(criteria):
            words = {_stem(w) for w in _WORD.findall(criterion)}
            best, best_score = None, 0
            for ln in lines:
                score = sum(1 for w in words if w in ln)
                if score > best_score:
                    best, best_score = ln, score
            need = max(1, (len(words) + 1) // 2)
            if best is not None and best_score >= need:
                items.append({"index": i, "verdict": "MET", "quote": best[:200], "feedback": ""})
            else:
                items.append(
                    {"index": i, "verdict": "NOT_MET", "quote": "", "feedback": f"'{criterion}'에 해당하는 내용을 찾지 못했어요."}
                )
        return LlmReply({"items": items}, self.model)


def get_client() -> LlmClient | None:
    """설정에 맞는 클라이언트. off면 None (AI 확인 안 함)."""
    s = get_settings()
    if s.LLM_PROVIDER == "fake":
        return FakeClient()
    if s.LLM_PROVIDER == "anthropic":
        return AnthropicClient(s)
    if s.LLM_PROVIDER == "openai":
        return OpenAICompatibleClient(s)
    return None
