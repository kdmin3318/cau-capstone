"""AI 팀원에게 물어보기 (11/10). 질문·답 기록 (하루 횟수 제한, 대화 이어 보기, 이어서 묻기 문맥)."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AssistantMessage(Base):
    __tablename__ = "assistant_messages"
    __table_args__ = (
        CheckConstraint("status IN ('DONE', 'FAILED')", name="ck_assistant_messages_status"),
        CheckConstraint("kind IN ('ASK', 'CRITERIA')", name="ck_assistant_messages_kind"),
        Index("ix_assistant_messages_user_team_time", "user_id", "team_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    # ASK: 채팅 질문, CRITERIA: 완료 조건 추천·점검 (11/12). 하루 횟수는 종류마다 따로 셈
    kind: Mapped[str] = mapped_column(String(10), nullable=False, server_default="ASK")
    question: Mapped[str] = mapped_column(Text, nullable=False)
    # 화면에 보여 줄 답 전체 (answer, quote, sources, tasks). 실패면 null
    answer: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(8), nullable=False)
    model: Mapped[str | None] = mapped_column(String(80))
    error: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
