"""AI 호출 기록 (11/16 회의: 속도·실패·비용을 한 곳에 꾸준히 쌓기).

기능 코드는 그대로 두고, AI 클라이언트에 기록하는 껍데기만 한 겹 씌움:

    client = ai_log.logged(get_client(), feature="ASK", prompt_version=PROMPT_VERSION, team_id=..., user_id=...)

- 성공이든 실패든 호출 한 번에 한 줄 (ai_calls). 네 기능이 같은 모양이라 바로 비교 가능
- 기록은 따로 연 세션에서 바로 저장: 부른 쪽이 실패해서 되돌려도(rollback) 실패 기록은 남음
- 기록 저장이 실패해도 AI 기능은 그대로 동작 (경고 로그만)
- 요약 보기: python -m app.scripts.ai_usage
"""

import logging
import re
import time
from collections.abc import Callable
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.ai_call import AiCall
from app.services.llm_client import LlmClient, LlmError, LlmReply, Usage

logger = logging.getLogger(__name__)

_clock = time.monotonic  # 테스트에서 바꿔 끼움


def error_kind(message: str) -> str:
    """실패 메시지를 종류로 묶음 (llm_client의 LlmError 문구 기준)."""
    if "Timeout" in message:
        return "TIMEOUT"
    m = re.search(r"HTTP (\d{3})", message)
    if m:
        return f"HTTP_{m.group(1)}"
    if "JSON" in message:
        return "BAD_JSON"
    if "차단" in message or "답 없음" in message:
        return "BLOCKED"
    if "끝내지 못함" in message:
        return "CUT_OFF"
    if re.search(r"Connect|Network|Transport|Protocol", message):
        return "NETWORK"
    return "OTHER"


def cost_usd(usage: Usage | None) -> Decimal | None:
    s = get_settings()
    if usage is None or usage.input_tokens is None or not (s.LLM_PRICE_INPUT_PER_MTOK or s.LLM_PRICE_OUTPUT_PER_MTOK):
        return None
    out = (usage.output_tokens or 0) + (usage.thinking_tokens or 0)
    dollars = (usage.input_tokens * s.LLM_PRICE_INPUT_PER_MTOK + out * s.LLM_PRICE_OUTPUT_PER_MTOK) / 1_000_000
    return Decimal(str(round(dollars, 6)))


def timeout_for(feature: str) -> tuple[int, int]:
    """(기다리는 초, 시간 초과 때 바로 다시 해 볼 횟수). 판정은 1분 주기 재판정이 있어서 바로 다시 안 함."""
    s = get_settings()
    if feature in ("JUDGE", "PREVIEW"):
        return s.LLM_TIMEOUT_SECONDS, 0
    if feature in ("ASK", "CRITERIA"):
        return s.LLM_TIMEOUT_CHAT_SECONDS, 1
    return s.LLM_TIMEOUT_LONG_SECONDS, 1  # MEMORY · PLAN · OUTPUT: 보내는 글이 길어서


class LoggedClient:
    """LlmClient와 똑같이 쓰고, 부를 때마다 ai_calls에 한 줄 남김."""

    def __init__(self, inner: LlmClient, *, feature: str, prompt_version: str, team_id: int | None,
                 user_id: int | None, session_factory: Callable[[], Session] = SessionLocal):
        self.inner = inner
        self.feature = feature
        self.prompt_version = prompt_version
        self.team_id = team_id
        self.user_id = user_id
        self._session_factory = session_factory
        # 기능마다 기다리는 시간 (11/17). get_client()가 부를 때마다 새 클라이언트라 바꿔도 다른 요청에 안 번짐
        if hasattr(inner, "_timeout"):
            inner._timeout, retries = timeout_for(feature)
            if hasattr(inner, "_timeout_retries"):
                inner._timeout_retries = retries

    @property
    def model(self) -> str:
        return getattr(self.inner, "model", "")

    def complete_json(self, system: str, user: str, *, criteria: list[str], content: str) -> LlmReply:
        return self._run(lambda: self.inner.complete_json(system, user, criteria=criteria, content=content))

    def chat_json(self, system: str, user: str, *, schema: dict) -> LlmReply:
        return self._run(lambda: self.inner.chat_json(system, user, schema=schema))

    def _run(self, call: Callable[[], LlmReply]) -> LlmReply:
        start = _clock()
        try:
            reply = call()
        except LlmError as e:
            self._save(start, status="FAILED", usage=e.usage, attempts=e.attempts, error=str(e), model=self.model)
            raise
        self._save(start, status="OK", usage=reply.usage, attempts=reply.attempts, error=None,
                   model=reply.model or self.model)
        return reply

    def _save(self, start: float, *, status: str, usage: Usage | None, attempts: int, error: str | None,
              model: str) -> None:
        row = AiCall(
            feature=self.feature, team_id=self.team_id, user_id=self.user_id,
            provider=get_settings().LLM_PROVIDER[:20], model=(model or "?")[:80],
            prompt_version=self.prompt_version[:20], status=status,
            error_kind=error_kind(error) if error is not None else None, error=error[:200] if error else None,
            duration_ms=max(0, round((_clock() - start) * 1000)), attempts=max(1, attempts or 1),
            input_tokens=usage.input_tokens if usage else None, output_tokens=usage.output_tokens if usage else None,
            thinking_tokens=usage.thinking_tokens if usage else None, cost_usd=cost_usd(usage),
        )
        try:
            with self._session_factory() as db:
                db.add(row)
                db.commit()
        except Exception:  # 기록 때문에 AI 기능이 멈추면 안 됨
            logger.warning("AI 호출 기록 저장 실패 (%s)", self.feature, exc_info=True)


def logged(client: LlmClient | None, *, feature: str, prompt_version: str, team_id: int | None = None,
           user_id: int | None = None) -> LlmClient | None:
    """get_client() 결과에 기록 껍데기를 씌움. AI가 꺼져 있으면(None) 그대로 None."""
    if client is None or isinstance(client, LoggedClient):
        return client
    return LoggedClient(client, feature=feature, prompt_version=prompt_version, team_id=team_id, user_id=user_id)
