"""AI 호출 기록 (11/16 회의). 기능마다 속도·실패·토큰·비용을 같은 모양으로 쌓아서 나중에 비교·가격 책정에 씀.

team_id·user_id에 외래 키를 걸지 않음: 이 기록은 따로 연 세션에서 바로 저장하는데, 호출한 쪽이 팀·작업 행을
잠근 채(FOR UPDATE) AI를 기다리는 경우가 있어서 외래 키 확인이 그 잠금을 기다리며 멈출 수 있음.
팀·사람이 지워져도 기록은 통계로 남아야 해서도 그게 맞음.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

FEATURES = ("ASK", "PLAN", "SPLIT", "REVISE", "CRITERIA", "MEMORY", "JUDGE", "PREVIEW", "OUTPUT")


class AiCall(Base):
    __tablename__ = "ai_calls"
    __table_args__ = (
        CheckConstraint("status IN ('OK', 'FAILED')", name="ck_ai_calls_status"),
        CheckConstraint(f"feature IN ({', '.join(repr(f) for f in FEATURES)})", name="ck_ai_calls_feature"),
        Index("ix_ai_calls_feature_time", "feature", "created_at"),
        Index("ix_ai_calls_team_time", "team_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    # ASK: 채팅 / PLAN: 첫 계획 / CRITERIA: 완료 조건 추천·점검 / MEMORY: AI 팀원 기억 반영 / JUDGE·PREVIEW: 완료 조건 확인
    # OUTPUT: AI 팀원 결과물(보고서·PPT)
    feature: Mapped[str] = mapped_column(String(10), nullable=False)
    team_id: Mapped[int | None] = mapped_column(BigInteger)
    user_id: Mapped[int | None] = mapped_column(BigInteger)  # 누른 사람. 1분 주기 판정처럼 사람이 없으면 null
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    # 시스템 프롬프트를 고치면 각 서비스의 PROMPT_VERSION을 올리기: 버전끼리 속도·실패·비용을 비교하려고
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False)
    # TIMEOUT, HTTP_503, BAD_JSON, BLOCKED, CUT_OFF, NETWORK, OTHER (실패 종류별로 세려고)
    error_kind: Mapped[str | None] = mapped_column(String(20))
    error: Mapped[str | None] = mapped_column(String(200))
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)  # 바로 다시 해 본 시간까지 포함
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="1")
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    thinking_tokens: Mapped[int | None] = mapped_column(Integer)
    # 설정한 단가(LLM_PRICE_*)로 계산한 달러 비용. 단가를 안 적었거나 토큰을 모르면 null (토큰은 남아서 나중에 계산 가능)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
