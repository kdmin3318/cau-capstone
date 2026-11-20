"""팀 하루 AI 사용량 (11/20 동민): 기능마다 횟수를 세던 것 → 모든 AI 기능을 통틀어 팀 하루 토큰 하나.

- 팀마다 하루(한국 시간) AI에 보낼 수 있는 토큰 AI_TEAM_DAILY_TOKENS. ai_calls의 입력+출력+생각 토큰을 더해서 셈
- 화면에는 횟수 대신 사용량만 ("오늘 팀 AI 사용량 35%"). 채팅처럼 토큰을 조금 쓰는 기능은 그만큼 많이 쓸 수 있음
- 사람이 누르는 기능만 셈: 채팅·계획·쪼개기·계획 수정·조건 추천·기억 반영·결과물.
  마감 판정(JUDGE)·미리 확인(PREVIEW)은 서비스의 핵심이라 한도에 안 걸리게 빼고 세지도 않음 (작업마다 따로 하루 10번)
- 넘을 것 같으면 AI를 부르기 전에 429. 결과물처럼 큰 요청은 보낼 글 길이로 어림해서 미리 막음

예전 응답의 remaining_today(남은 횟수)는 화면이 바뀔 때까지 남겨 둠: 남은 토큰 ÷ 그 기능의 최근 평균으로 어림
"""

from datetime import datetime, time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.time import KST, today_kst
from app.models.ai_call import AiCall

COUNTED = ("ASK", "PLAN", "SPLIT", "REVISE", "CRITERIA", "MEMORY", "OUTPUT")
CHARS_PER_TOKEN = 1.5  # 한국어 글자 → 토큰 어림 (보내기 전에 넘을지 볼 때만)
DEFAULT_TOKENS = {"ASK": 6_000, "CRITERIA": 2_000, "PLAN": 5_000, "SPLIT": 3_000, "REVISE": 8_000,
                  "MEMORY": 10_000, "OUTPUT": 30_000}  # 아직 기록이 없을 때 한 번 어림
MESSAGE = "오늘 팀이 쓸 수 있는 AI 사용량을 다 썼어요. 내일 다시 써 주세요."


def _day_start() -> datetime:
    return datetime.combine(today_kst(), time(0), tzinfo=KST)


def _tokens():
    return (func.coalesce(AiCall.input_tokens, 0) + func.coalesce(AiCall.output_tokens, 0)
            + func.coalesce(AiCall.thinking_tokens, 0))


def usage(db: Session, team_id: int) -> dict:
    """{used_tokens, limit_tokens, percent, by_feature}. 화면: 사용량 막대."""
    limit = get_settings().AI_TEAM_DAILY_TOKENS
    rows = db.execute(select(AiCall.feature, func.sum(_tokens())).where(
        AiCall.team_id == team_id, AiCall.feature.in_(COUNTED), AiCall.created_at >= _day_start())
        .group_by(AiCall.feature)).all()
    by = {f: int(n or 0) for f, n in rows}
    used = sum(by.values())
    return {"used_tokens": used, "limit_tokens": limit, "percent": min(100, round(used * 100 / limit)) if limit else 100,
            "by_feature": by}


def check(db: Session, team_id: int, *, code: str, need_chars: int = 0) -> None:
    """한도를 넘었거나, 이번에 보낼 글(need_chars)까지 더하면 넘으면 429 code."""
    u = usage(db, team_id)
    if u["used_tokens"] + int(need_chars / CHARS_PER_TOKEN) >= u["limit_tokens"]:
        raise AppError(429, code, MESSAGE)


def remaining_estimate(db: Session, team_id: int, feature: str) -> int:
    """예전 remaining_today 칸용: 남은 토큰 ÷ 그 기능 최근 평균."""
    u = usage(db, team_id)
    recent = select(_tokens().label("t")).where(AiCall.feature == feature, AiCall.status == "OK") \
        .order_by(AiCall.id.desc()).limit(20).subquery()
    avg = db.scalar(select(func.avg(recent.c.t))) or 0
    per = float(avg) if avg and float(avg) > 0 else DEFAULT_TOKENS.get(feature, 5_000)
    return int(max(0, u["limit_tokens"] - u["used_tokens"]) // per)
